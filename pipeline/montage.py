import json
import os
import shutil
import subprocess
import sys

from .common import ROOT, VIDEO, SCRIPTS, duration, read, run, selected_track
from .quality import check_edit


def collect(ch):
    base = f'projects/{ch.parent.name}/{ch.name}'
    public = VIDEO / 'public' / base
    code = VIDEO / 'src/chapters' / ch.parent.name / ch.name
    if code.resolve() != code or public.resolve() != public:
        raise ValueError('Проверьте путь сборки')
    if code.exists():
        shutil.rmtree(code)
    code.mkdir(parents=True)
    if public.exists():
        shutil.rmtree(public)
    public.mkdir(parents=True)
    for name in ('anim', 'stock'):
        dst = public / name
        if (ch / name).exists():
            shutil.copytree(ch / name, dst, ignore=shutil.ignore_patterns('code', '*.txt', '*.md', '.*'))
    if (ch / 'anim/code').exists():
        shutil.copytree(ch / 'anim/code', code, dirs_exist_ok=True)
    (code / 'paths.ts').write_text(f"export const BASE = '{base}';\n"
                                   "export const DIR = `${BASE}/anim`;\nexport const STOCK = `${BASE}/stock`;\n")
    return code, public


def prepare(ch):
    board = check_edit(ch)
    if any(s['kind'] == 'animation' for s in board['shots']):
        run(sys.executable, ROOT / 'tools/build_scenes_json.py', ch / 'anim')
    code, public = collect(ch)
    voice = ch / 'voice'
    shutil.copyfile(voice / 'voice.wav', public / 'voice.wav')
    (public / 'music').mkdir(exist_ok=True)
    cues = []
    for i, name in enumerate(board['tracks']):
        wav = public / 'music' / f'cue{i:02}.wav'
        lufs = subprocess.check_output([sys.executable, SCRIPTS / 'music_prep.py',
                                       selected_track(name), wav, '--seconds', '40'])
        cues.append({'src': wav.relative_to(VIDEO / 'public').as_posix(), 'lufs': float(lufs)})
    data = {
        'base': public.relative_to(VIDEO / 'public').as_posix(),
        'id': f'Film-{ch.name}', 'label': board['title'],
        'words': read(voice / 'voice.captions.json'), 'silences': read(voice / 'voice.silences.json'),
        'durationMs': round(duration(voice / 'voice.wav') * 1000), 'musicCues': cues,
        'leadS': board.get('leadS', 0.5), 'gaps': board.get('gaps', []),
        'sceneSfx': board.get('sceneSfx', []), 'accents': board.get('accents', []),
    }
    lines = ["import {buildChapter} from '../../../chapter/build';"]
    plans = []
    scenes = set()
    for shot in board['shots']:
        plan = {'start': shot['start'], 'xIn': shot.get('xIn', 10)}
        if shot['kind'] == 'animation':
            scenes.add(shot['scene'])
            plan['anchors'] = shot['anchors']
            plans.append('{...'+json.dumps(plan)+', scene: '+shot['scene']+'}')
        else:
            plan['stock'] = {'src': shot['file'], 'credit': shot['credit'],
                             'opts': {'startFromSeconds': shot.get('offset', 0)}}
            plans.append(json.dumps(plan, ensure_ascii=False))
    if scenes:
        lines.append("import {" + ', '.join(sorted(scenes)) + "} from './scenes';")
    lines.extend(['export default buildChapter({', '  ...' + json.dumps(data, ensure_ascii=False) + ',',
                  '  plans: () => [', *['    ' + p + ',' for p in plans], '  ],'])
    if 'calloutAt' in board:
        lines.append('  callout: () => ' + json.dumps(board['calloutAt']) + ',')
    lines.append('});')
    (code / f'{ch.name}.config.tsx').write_text('\n'.join(lines) + '\n')


def register(items):
    imports = ["import {registerRoot} from 'remotion';", "import {makeRoot} from './Root';"]
    cards = []
    for ch in items:
        board = read(ch / 'storyboard.json')
        cards.append({'n': int(ch.name[2:]), 'title': board['title'], 'subtitle': board.get('subtitle', '')})
        imports.append(f"import {ch.name} from './chapters/{ch.parent.name}/{ch.name}/{ch.name}.config';")
    names = ', '.join(ch.name for ch in items)
    logo = items[0].parent / 'logo.png'
    relative = ''
    if logo.is_file():
        relative = f'projects/{logo.parent.name}/logo.png'
        target = VIDEO / 'public' / relative
        if target.resolve() != target:
            raise ValueError('Проверьте путь логотипа')
        shutil.copyfile(logo, target)
    imports.append('registerRoot(makeRoot([' + names + '], ' + json.dumps(cards, ensure_ascii=False)
                   + ', ' + json.dumps(relative) + '));')
    (VIDEO / 'src/active.ts').write_text('\n'.join(imports) + '\n')
    os.environ['REMOTION_ENTRY'] = 'src/active.ts'


def sounds():
    folder = VIDEO / 'public/sfx'
    if not all((folder / (name + '.wav')).exists() for name in
               ('tick', 'clack', 'swish', 'hiss', 'thud', 'whoosh')):
        run(SCRIPTS / 'sfx.sh')
