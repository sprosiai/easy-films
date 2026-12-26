import json
import re
import subprocess
from collections import Counter, defaultdict
from fractions import Fraction

from .common import chapters, digest, duration, read, require, selected_track


def streams(path):
    data = subprocess.check_output(['ffprobe', '-v', 'error', '-show_streams', '-of', 'json', path])
    return {s['codec_type']: s for s in json.loads(data)['streams']}


def check_timestamps(path):
    # A concat with incompatible time bases can still report exactly 30 fps on average.
    timestamps = subprocess.check_output([
        'ffprobe', '-v', 'error', '-select_streams', 'v:0', '-show_entries', 'packet=dts_time',
        '-of', 'csv=p=0', path
    ], text=True)
    previous = None
    for line in timestamps.splitlines():
        now = float(line.split(',')[0])
        if previous is not None:
            require(abs(now - previous - 1 / 30) < 0.001,
                    f'Нарушение шага 30 fps около {now:.3f} с. Проверь шкалу времени при склейке')
        previous = now
    require(previous is not None, 'Нет видеопакетов')


def check_movie(path):
    check_timestamps(path)
    info = streams(path)
    video = info['video']
    require((video['codec_name'], video['width'], video['height'], Fraction(video['avg_frame_rate']))
            == ('h264', 1920, 1080, 30), f'Проверь формат {path}')
    require(info['audio']['codec_name'] == 'aac', 'Ожидается AAC')
    result = subprocess.run(['ffmpeg', '-hide_banner', '-nostats', '-xerror', '-i', path,
                             '-vf', 'blackdetect=d=0.8:pix_th=0.05', '-af', 'ebur128=peak=true',
                             '-f', 'null', '-'], capture_output=True, text=True, check=True)
    log = result.stderr
    require('black_start:' not in log, 'Чёрный экран ≥ 0,8 с')
    levels = re.findall(r'I:\s+([-\d.inf]+) LUFS', log)
    peaks = re.findall(r'Peak:\s+([-\d.inf]+) (?:dBFS|dBTP)', log)
    require(levels and peaks, 'Нет результата замера громкости или пика FFmpeg')
    loudness, peak = float(levels[-1]), float(peaks[-1])
    require(peak < 0, f'Пик звука {peak} dBTP. Проверь мастеринг')
    require(abs(loudness + 14) <= 0.7, f'Громкость {loudness} LUFS')
    require(abs(float(video['duration']) - float(info['audio']['duration'])) < 0.15,
            'Длительности аудио и видео расходятся')
    return {'seconds': duration(path), 'LUFS': loudness, 'peak_dBTP': peak}


def check_reuse(project):
    uses = defaultdict(list)
    music = {}
    for ch in chapters(project):
        board = read(ch / 'storyboard.json')
        number = int(ch.name[2:])
        for track in set(board['tracks']):
            require(number - music.get(track, -5) >= 5, f'Слишком ранний повтор музыки {track}')
            music[track] = number
        for shot in board['shots']:
            if shot.get('kind') in ('video', 'image') and shot.get('source'):
                history = uses[shot['source']]
                n = int(ch.name[2:])
                if shot['kind'] == 'video' and history:
                    require(n - history[-1] >= 2, f"Повтор видео {shot['source']} в {ch.name}")
                history.append(n)
                require(len(history) <= 3, f"Больше трёх повторов {shot['source']}")


def check_edit(ch):
    board = read(ch / 'storyboard.json')
    shots = board['shots']
    require(shots and shots[0]['start'] == 0, 'Первый план должен начинаться в 0')
    if ch.name == 'ch01':
        require(shots[0]['kind'] == 'video', 'Фильм должен начинаться живым видео')
    voice = ch / 'voice'
    require(read(voice / 'source.json')['text'] == digest(voice / 'voice.txt'), 'Текст озвучки изменился')
    length = duration(voice / 'voice.wav')
    words = read(voice / 'voice.captions.json')
    require(words and words[-1]['endMs'] <= 1000 * length + 200, 'Проверь тайминги диктора')
    end = length + board.get('leadS', 0.5) + 1.5 + sum(g[1] for g in board.get('gaps', [])) / 1000
    require(all(0 <= w['startMs'] < w['endMs'] <= 1000 * length + 200 and w['text'].strip() for w in words)
            and all(a['startMs'] <= b['startMs'] for a, b in zip(words, words[1:])), 'Проверьте порядок слов')
    for cue in board.get('sceneSfx', []):
        require(re.fullmatch(r'sfx/[a-z0-9-]+\.wav', cue['src']), 'Недопустимый путь эффекта')
    tracks = board['tracks']
    require(not tracks or len(tracks) * 40 >= end, 'Недостаточно музыки')
    for i, track in enumerate(tracks):
        audio = selected_track(track)
        require(duration(audio) >= min(40, end), f'Короткий трек {track}')
        rights = audio.with_suffix('.txt')
        require(rights.is_file() and rights.read_text().strip(), f'Укажите права в {rights.name}')
        require(not i or track != tracks[i - 1], 'Два одинаковых трека подряд')
    totals = Counter()
    licenses = (ch / 'stock/LICENSES.txt').read_text().splitlines()
    for i, shot in enumerate(shots):
        stop = shots[i + 1]['start'] if i + 1 < len(shots) else end
        seconds = stop - shot['start']
        require(0 < seconds <= 8.5, f'План {i + 1} длится {seconds:.2f} с')
        require(isinstance(shot.get('xIn', 10), int) and 0 <= shot.get('xIn', 10) <= 30 and shot.get('offset', 0) >= 0, 'Проверьте переход и смещение')
        kind = shot['kind']
        totals[kind] += seconds
        if kind == 'animation':
            require(re.fullmatch(r'Scene\d+', shot['scene']) and len(shot['anchors']) >= 2,
                    'Укажи SceneNN и якоря')
            anchors = shot['anchors']
            require(all(isinstance(a, list) and len(a) == 2 and
                        all(isinstance(v, (int, float)) and v >= 0 for v in a) for a in anchors),
                    'Якорь должен содержать две отметки времени')
            require(all(a[0] < b[0] and a[1] < b[1] for a, b in zip(anchors, anchors[1:])),
                    'Якоря должны идти по возрастанию')
            require((ch / 'anim/code/scenes.tsx').is_file(), 'Отсутствует код анимации')
            continue
        name = shot['file']
        path = ch / 'stock' / name
        require(kind in ('video', 'image') and re.fullmatch(r'[\w-]+\.(?:mp4|png|webp|jpg|jpeg)', name, re.I) and path.is_file() and not path.is_symlink(), f'Проверьте {name}')
        require(shot['credit'].strip() and shot['source'].strip(), f'Нет подписи или источника {name}')
        require(any(line.startswith(name + ' | ' + shot['source'] + ' | ') and line.split(' | ')[-1].strip() for line in licenses),
                f'Нет записи в LICENSES.txt для {name}')
        require((kind == 'video') == (path.suffix.lower() == '.mp4'), f'Проверь тип {name}')
        if kind == 'video':
            video = streams(path)['video']
            require(video['height'] >= 720 and video['width'] > video['height'], f'Размер {name}')
            transition = shots[i + 1].get('xIn', 10) / 30 if i + 1 < len(shots) else 0
            require(duration(path) >= seconds + transition + shot.get('offset', 0) - 0.04,
                    f'Слишком короткий {name}')
        if name.startswith('ии-'):
            require(shot['credit'] == 'AI Generation', 'Добавь подпись AI Generation')
    for kind, target in [('video', .6), ('image', .2), ('animation', .2)]:
        share = totals[kind] / end
        require(abs(share - target) <= .07, f'{kind}: доля {share:.0%}, цель {target:.0%}')
    check_reuse(ch.parent)
    return board
