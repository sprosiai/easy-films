"""Разметка слов в записи. Запуск с разрешением на загрузку модели."""
import argparse
import json
import os
import sys
import subprocess
from pathlib import Path


def timings(segments, script=None):
    words = []
    for segment in segments:
        for word in segment.words or []:
            start, end = round(word.start * 1000), round(word.end * 1000)
            if not word.word.strip() or end <= start:
                continue
            words.append(dict(text=word.word.strip(), startMs=start, endMs=end,
                              timestampMs=(start+end)//2, confidence=round(word.probability, 3)))
    if not words:
        raise ValueError('Слов не найдено. Проверьте запись или задайте тайминги вручную')
    if script:
        tokens = script.split()
        if len(tokens) == len(words):
            for entry, token in zip(words, tokens):
                entry['text'] = token
        else:
            print('Число слов не совпало. Проверьте распознанные слова вручную')
    return words


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('audio', type=Path)
    parser.add_argument('--lang', default='ru')
    parser.add_argument('--model', default=os.getenv('WHISPER_MODEL', 'small'))
    parser.add_argument('--device', choices=['cpu', 'cuda'], default='cpu')
    parser.add_argument('--out', type=Path)
    parser.add_argument('--text', type=Path)
    args = parser.parse_args()
    if os.getenv('ALLOW_ALIGN') != '1':
        sys.exit('Для загрузки модели задайте ALLOW_ALIGN=1')
    try:
        from faster_whisper import WhisperModel
    except ImportError:
        sys.exit('Установите video/requirements-captions.txt в отдельной среде Python')
    compute = 'int8' if args.device == 'cpu' else 'float16'
    model = WhisperModel(args.model, device=args.device, compute_type=compute)
    # Decode with the same FFmpeg as the editor. PyAV 19 removed metadata_errors.
    import numpy as np
    pcm = subprocess.check_output(['ffmpeg', '-nostdin', '-v', 'error', '-protocol_whitelist',
                                   'file', '-i', args.audio.resolve(), '-ar', '16000', '-ac', '1',
                                   '-f', 'f32le', '-'])
    samples = np.frombuffer(pcm, dtype='<f4').copy()
    segments, _ = model.transcribe(samples, language=args.lang, word_timestamps=True)
    script = args.text.read_text(encoding='utf-8') if args.text else None
    try:
        words = timings(segments, script)
    except ValueError as error:
        sys.exit(str(error))
    out = args.out or args.audio.with_suffix('.captions.json')
    out.write_text(json.dumps(words, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(f'Размечено слов: {len(words)}')


if __name__ == '__main__':
    main()
