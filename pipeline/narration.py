"""Импорт записи и проверенных вручную таймингов слов."""
import tempfile
from pathlib import Path
from .common import SCRIPTS, digest, duration, read, require, run, save
import sys


def attach(ch, audio, captions):
    folder = ch / 'voice'
    text = folder / 'voice.txt'
    require(text.read_text().strip(), 'Запишите реплики в voice/voice.txt')
    require(audio.is_file() and audio.suffix.lower() == '.wav', 'Выберите локальный WAV')
    require(not (folder / 'voice.wav').exists(), 'Сохраните старую запись отдельно')
    with tempfile.TemporaryDirectory(dir=folder) as tmp:
        work = Path(tmp)
        wav = work / 'voice.wav'
        run('ffmpeg', '-nostdin', '-v', 'error', '-protocol_whitelist', 'file', '-f', 'wav',
            '-i', audio.resolve(), '-ar', '48000', '-ac', '1', '-c:a', 'pcm_s16le', wav)
        if captions:
            words = read(captions)
            end = duration(wav) * 1000
            require(words and all(0 <= w['startMs'] < w['endMs'] <= end and w['text'].strip()
                                  for w in words), 'Проверьте тайминги')
            save(work / 'voice.captions.json', words)
        run(sys.executable, SCRIPTS / 'silences.py', wav, work / 'voice.silences.json')
        save(work / 'source.json', {'provider': 'local', 'text': digest(text)})
        for name in ['voice.captions.json', 'voice.silences.json', 'source.json', 'voice.wav']:
            if (work / name).exists():
                (work / name).replace(folder / name)
            else:
                (folder / name).unlink(missing_ok=True)
