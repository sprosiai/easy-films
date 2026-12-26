#!/usr/bin/env python3
"""Production commands for the director. Run from the repository root."""
import argparse
import fcntl
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from pipeline import montage, preview, quality, storage
from pipeline.common import (ROOT, SCRIPTS, VIDEO, identity, chapters, digest, fingerprint, output,
                             logged_run, read, require, run, save)


def initialize(project, script, mode):
    require(not project.exists(), 'Проект уже существует. Используйте status')
    raw = script.read_text(encoding='utf-8-sig')
    headings = list(re.finditer(r'(?im)^(?:#{1,4}[ \t]*)?(?:\[[^\]\n]+\][ \t]*)?(?:глава|chapter|эпизод)[ \t]+\d+\b[^\n]*', raw))
    parts = [(m.group().lstrip('# ').strip(), raw[m.end():headings[i + 1].start() if i + 1 < len(headings) else None])
             for i, m in enumerate(headings)] or [(project.name, raw)]
    if headings and raw[:headings[0].start()].strip():
        parts[0] = (parts[0][0], raw[:headings[0].start()] + parts[0][1])
    require(0 < len(parts) <= 99 and raw.strip(), 'Ожидается от 1 до 99 глав')
    project.parent.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=project.parent) as tmp:
        folder = Path(tmp)
        shutil.copyfile(script, folder / 'scenario.md')
        state = {'mode': mode, 'script': digest(script), 'chapters': {}}
        for n, (title, text) in enumerate(parts, 1):
            ch = folder / f'ch{n:02}'
            for name in ('voice', 'stock', 'anim'):
                (ch / name).mkdir(parents=True)
            (ch / 'brief.md').write_text(text.strip() + '\n')
            (ch / 'voice/voice.txt').touch()
            (ch / 'stock/LICENSES.txt').touch()
            save(ch / 'storyboard.json', {'title': title, 'subtitle': '', 'shots': [], 'tracks': []})
            state['chapters'][ch.name] = {}
        save(folder / 'production.json', state)
        folder.rename(project)
    print(project.name, len(parts), mode)


def voice(ch, provider):
    folder = ch / 'voice'
    text = folder / 'voice.txt'
    wav = folder / 'voice.wav'
    require(text.read_text().strip(), 'Сначала выделите реплики в voice/voice.txt')
    if os.getenv('GITHUB_ACTIONS') == 'true' and (ch.parent / 'media.json').exists():
        require(str(wav.relative_to(ROOT)) not in read(ch.parent / 'media.json'),
                'Запись уже сохранена. Сначала restore')
    stamp = {'text': digest(text), 'provider': provider}
    manifest = folder / 'source.json'
    if wav.exists():
        require(manifest.exists() and read(manifest) == stamp, 'Сохрани предыдущую озвучку отдельно перед заменой')
        return
    require(os.getenv('ALLOW_TTS') == '1', 'Синтез отключён. Проверьте тариф и ALLOW_TTS')
    temp = folder / 'pending.wav'
    if provider == 'lumean':
        run(sys.executable, SCRIPTS / 'tts_lumean.py', text, temp, '--tag', f'{ch.parent.name}/{ch.name}')
    else:
        run(sys.executable, SCRIPTS / 'tts.py', text, temp)
    temp.with_suffix('.json').replace(folder / 'voice.json')
    for name in ('voice.captions.json', 'voice.silences.json'):
        (folder / name).unlink(missing_ok=True)
    save(manifest, stamp)
    temp.replace(wav)


def align(ch):
    folder = ch / 'voice'
    wav = folder / 'voice.wav'
    require(read(folder / 'source.json')['text'] == digest(folder / 'voice.txt'), 'Текст озвучки изменился')
    require(os.getenv('ALLOW_ALIGN') == '1', 'faster-whisper загружает модели. Проверьте ALLOW_ALIGN')
    run(sys.executable, SCRIPTS / 'silences.py', wav, folder / 'voice.silences.json')
    run(sys.executable, SCRIPTS / 'transcribe.py', wav, '--lang', 'ru', '--text', folder / 'voice.txt')


def needs_approval(mode, ch):
    return mode == 'MANUAL' or (mode == 'REVIEW' and ch.name == 'ch01')


def current(ch, record):
    mp4 = output(ch.parent, ch.name)
    return bool(record and mp4.is_file() and record['inputs'] == fingerprint(ch)
                and record['video'] == digest(mp4))


def ready(ch, state):
    record = state['chapters'][ch.name]
    return (current(ch, record) and record.get('review')
            and (not needs_approval(state['mode'], ch) or record.get('approved')))


def check_gate(ch, state, archived=False):
    for earlier in chapters(ch.parent):
        if earlier == ch:
            break
        if needs_approval(state['mode'], earlier):
            if archived:
                record = state['chapters'][earlier.name]
                files = read(ch.parent / 'media.json')
                movie = output(ch.parent, earlier.name).relative_to(ROOT).as_posix()
                approved = (record.get('review') and record.get('approved')
                            and files.get(movie) == record['video']
                            and fingerprint(earlier, files) == record['inputs'])
            else:
                approved = ready(earlier, state)
            require(approved, f'Нужно одобрение {earlier.name}')


def status(project, state, brief=False):
    print(project.name, state['mode'])
    for ch in chapters(project):
        record = state['chapters'][ch.name]
        board = read(ch / 'storyboard.json')
        if current(ch, record):
            stage = 'визуальная проверка'
            if record.get('review'):
                stage = 'одобрение' if needs_approval(state['mode'], ch) and not record.get('approved') else 'готово'
        else:
            stage = 'обновить монтаж' if record else 'подготовка'
        if brief and stage == 'готово':
            continue
        print(ch.name, stage, '| планы', len(board['shots']), '| голос', (ch / 'voice/voice.wav').exists(),
              '| тайминги', (ch / 'voice/voice.captions.json').exists(), '| стоки', len(list((ch / 'stock').glob('*.mp4'))),
              '| анимации', (ch / 'anim/code/scenes.tsx').exists(), '| музыка', len(board['tracks']))
        if brief:
            return
    if brief:
        print('Все главы готовы')
    if state.get('film'):
        print('Фильм:', 'готов' if valid_film(project, state) else 'требует пересборки или restore')


def render(ch, state):
    check_gate(ch, state)
    montage.sounds()
    montage.prepare(ch)
    montage.register([ch])
    before = fingerprint(ch)
    video = output(ch.parent, ch.name)
    temp = video.with_stem(video.stem + '-pending')
    logged_run(temp.stem, SCRIPTS / 'render.sh', 'Film-' + ch.name, temp.stem,
                   env={**os.environ, 'SKIP_QC': '1'})
    qc = temp.with_suffix('.qc.json')
    logged_run(temp.stem + '-qc', sys.executable, SCRIPTS / 'qc_shots.py', temp)
    metrics = quality.check_movie(temp)
    require(before == fingerprint(ch), 'Исходники изменились за время рендера')
    temp.replace(video)
    save(video.with_suffix('.qc.json'), {**read(qc), 'video': str(video)})
    qc.unlink()
    state['chapters'][ch.name] = {'inputs': before, 'video': digest(video), **metrics}
    state.pop('film', None)


def valid_film(project, state):
    movie = output(project, 'film')
    return (state.get('film') and movie.is_file() and digest(movie) == state['film']['sha256']
            and state['film'].get('identity', {}) == identity(project)
            and state['film'].get('midAfter', '') == os.getenv('MID_AFTER', '')
            and all(ready(ch, state) for ch in chapters(project)))


def finish(project, state):
    items = chapters(project)
    require(all(ready(ch, state) for ch in items), 'Проверьте status и недостающие согласования')
    quality.check_reuse(project)
    montage.sounds()
    for ch in items:
        montage.prepare(ch)
    montage.register(items)
    branding = identity(project)
    movie = output(project, 'film')
    temp = movie.with_stem(movie.stem + '-pending')
    logged_run(temp.stem, SCRIPTS / 'film.sh', temp.stem, project.name, 'Film', str(len(items)))
    metrics = quality.check_movie(temp)
    require(branding == identity(project) and all(ready(ch, state) for ch in items), 'Главы изменились во время сборки')
    temp.replace(movie)
    state['film'] = {'identity': branding, 'sha256': digest(movie), 'midAfter': os.getenv('MID_AFTER', ''), **metrics}
    print(movie, metrics)


def doctor():
    for command in ('node', 'npm', 'ffmpeg', 'ffprobe'):
        print(command, shutil.which(command) or 'отсутствует')
    print('Remotion', (VIDEO / 'node_modules/.bin/remotion').exists())
    for key in ('LUMEAN_API_KEY', 'GEMINI_API_KEY', 'R2_ACCOUNT_ID', 'LUMEAN_VOICE_ID',
                'R2_ACCESS_KEY_ID', 'R2_SECRET_ACCESS_KEY', 'R2_BUCKET'):
        print(key, 'задано' if os.getenv(key) else 'отсутствует локально')


def main():
    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers(dest='action', required=True)
    commands.add_parser('doctor')
    commands.add_parser('sounds')
    for action in ('init', 'status', 'film', 'deliver', 'backup', 'restore', 'checkpoint', 'voice',
                   'record', 'align', 'collect', 'prepare', 'render', 'preview', 'review', 'approve'):
        cmd = commands.add_parser(action)
        cmd.add_argument('project')
        if action == 'checkpoint':
            cmd.add_argument('--stage', action='store_true')
        if action == 'status':
            cmd.add_argument('--next', action='store_true')
        if action == 'init':
            cmd.add_argument('scenario', type=Path)
            cmd.add_argument('--mode', choices=['AUTO', 'REVIEW', 'MANUAL'], default='REVIEW')
        if action in ('voice', 'record', 'align', 'collect', 'prepare', 'render', 'preview', 'review', 'approve'):
            cmd.add_argument('chapter', type=int)
        if action == 'record':
            cmd.add_argument('wav', type=Path)
            cmd.add_argument('captions', nargs='?', type=Path)
        if action == 'voice':
            cmd.add_argument('--provider', choices=['lumean', 'gemini'], default='lumean')
        if action in ('approve', 'review'):
            cmd.add_argument('note')
    a = parser.parse_args()
    if a.action == 'doctor':
        return doctor()
    if a.action == 'sounds':
        return montage.sounds()
    require(re.fullmatch('[a-z0-9][a-z0-9-]*', a.project), 'Используйте латиницу, цифры, дефис')
    project = ROOT / 'projects' / a.project
    for target in (VIDEO / 'out', VIDEO / 'public', VIDEO / 'src/chapters', ROOT / 'previews'):
        require(target.resolve() == target, 'Проверьте рабочие каталоги')
    require(not project.is_symlink() and not project.parent.is_symlink(), 'Ссылка вместо проекта')
    if a.action == 'init':
        return initialize(project, a.scenario, a.mode)
    require(not any(p.is_symlink() for p in project.rglob('*')), 'В проекте есть символическая ссылка')
    manifest = project / 'production.json'
    state = read(manifest)
    require(state['script'] == digest(project / 'scenario.md'), 'Изменился исходный сценарий. Сверь главы')
    require(list(state['chapters']) == [ch.name for ch in chapters(project)], 'Проверьте папки глав')
    if a.action == 'checkpoint':
        return storage.checkpoint(project, a.stage)
    if a.action == 'status':
        return status(project, state, a.next)
    if hasattr(a, 'chapter'):
        ch = project / f'ch{a.chapter:02}'
        require(ch.name in state['chapters'], 'Нет главы')
        on_runner = os.getenv('GITHUB_ACTIONS') == 'true' and a.action in ('voice', 'align') and (project / 'media.json').exists()
        check_gate(ch, state, archived=on_runner)
    if a.action == 'record':
        from pipeline.narration import attach
        return attach(ch, a.wav, a.captions)
    if a.action == 'voice':
        return voice(ch, a.provider)
    if a.action == 'align':
        return align(ch)
    if a.action == 'collect':
        if (ch / 'anim/README.md').exists():
            run(sys.executable, ROOT / 'tools/build_scenes_json.py', ch / 'anim')
        return montage.collect(ch)
    if a.action == 'prepare':
        montage.sounds()
        montage.prepare(ch)
        return montage.register([ch])
    if a.action in ('render', 'preview'):
        if a.action == 'render':
            render(ch, state)
            # A failed preview must never require re-rendering the master.
            save(manifest, state)
        record = state['chapters'][ch.name]
        if a.action == 'preview':
            require(current(ch, record), 'Нет актуальной проверенной главы. Проверьте status и restore')
        print(ch.name, '· QC OK ·', round(record['seconds'], 2), 'с ·', record['LUFS'], 'LUFS')
        compact = a.action == 'preview' or needs_approval(state['mode'], ch)
        return preview.make(ch, output(project, ch.name), record, compact=compact)
    elif a.action in ('review', 'approve'):
        record = state['chapters'][ch.name]
        require(current(ch, record) and a.note.strip(), 'Нужны актуальная глава и комментарий')
        if a.action == 'approve':
            require(record.get('review'), 'Сначала проведи визуальную проверку')
            record['approved'] = a.note
        else:
            record.pop('approved', None)
            record['review'] = a.note
    elif a.action == 'film':
        finish(project, state)
    elif a.action == 'deliver':
        require(valid_film(project, state), 'Нет проверенного актуального фильма')
        credits = project / 'credits.txt'
        require(credits.read_text().strip(), 'Подготовь титры и источники')
        require(os.getenv('ALLOW_R2') == '1', 'Для отправки задайте ALLOW_R2=1')
        if storage.via_actions():
            from pipeline.remote_storage import deliver
            return deliver(project, credits)
        run(sys.executable, SCRIPTS / 'upload_r2.py', output(project, 'film'), '--extra', credits,
            '--receipt', project / 'delivery.json')
    elif a.action in ('backup', 'restore'):
        return storage.sync(project, a.action == 'restore')
    save(manifest, state)


if __name__ == '__main__':
    try:
        (ROOT / '.cache').mkdir(exist_ok=True)
        with (ROOT / '.cache/production.lock').open('w') as lock:
            if sys.argv[1:2] not in (['status'], ['doctor']):
                fcntl.flock(lock, fcntl.LOCK_EX)
            main()
    except (ValueError, TypeError, IndexError, KeyError, OSError, subprocess.CalledProcessError) as error:
        sys.exit(f'Easy Films: {error}')
