"""Content-addressed media checkpoints. Only the manifest belongs in Git."""

import os
import subprocess
import re

from . import local_storage
from .common import EXTRAS, ROOT, chapters, digest, output, read, require, save, sources


def media(project):
    for name in EXTRAS:
        if (project / name).is_file():
            yield project / name
    for ch in chapters(project):
        for p in sources(ch):
            if p.suffix.lower() in ('.mp4', '.webm', '.mov', '.wav', '.mp3', '.jpg', '.jpeg', '.webp', '.png') or (
                    p.parent.name == 'voice' and p.suffix == '.json'):
                yield p
        if output(project, ch.name).is_file():
            yield output(project, ch.name)
        board = ch / 'storyboard.json'
        for track in (read(board).get('tracks', []) if board.exists() else []):
            from .common import selected_track
            audio = selected_track(track)
            yield audio
            yield audio.with_suffix('.txt')
    if output(project, 'film').is_file():
        yield output(project, 'film')


def use_r2():
    return os.getenv('ALLOW_R2') == '1'


def via_actions():
    return use_r2() and os.getenv('R2_TRANSPORT') == 'actions'


def sync(project, restore=False):
    require(os.getenv('R2_TRANSPORT', 'direct') in ('direct', 'actions'), 'Проверьте R2_TRANSPORT')
    if os.getenv('R2_TRANSPORT') == 'actions':
        require(use_r2(), 'Для GitHub Actions нужно ALLOW_R2=1')
    transport = local_storage
    if via_actions():
        from . import remote_storage as transport
    remote = use_r2() and not via_actions()
    if remote:
        from video.scripts.upload_r2 import client, exists
        s3, bucket = client()
    paths = {}
    manifest = project / 'media.json'
    prefix = f'films/{project.name}/'
    if restore:
        for name, sha in read(manifest).items():
            p = (ROOT / name).resolve()
            require(re.fullmatch('[a-f0-9]{64}', sha) and not name.startswith('/') and p == ROOT / name, 'Проверьте манифест')
            require((p.is_relative_to(project) and (p.suffix.lower() in
                     ('.wav', '.mp3', '.mp4', '.mov', '.webm', '.png', '.jpg', '.jpeg', '.webp')
                     or (p.parent.name == 'voice' and p.suffix == '.json')))
                    or (p.is_relative_to(ROOT / 'music') and p.suffix in ('.mp3', '.txt'))
                    or p in [output(project, c.name) for c in chapters(project)]
                    or p == output(project, 'film'), 'Некорректный путь медиа')
            if p.exists():
                require(digest(p) == sha, f'Локальная версия отличается: {name}')
                continue
            if not remote:
                paths[p] = sha
                continue
            p.parent.mkdir(parents=True, exist_ok=True)
            temp = p.with_name('.' + p.name + '.part')
            require(not temp.is_symlink(), 'Проверьте путь загрузки')
            s3.download_file(bucket, prefix + sha, str(temp))
            require(digest(temp) == sha, f'Ошибка SHA256 {name}')
            temp.replace(p)
        if paths:
            transport.sync(project, paths, restore=True)
        return
    files = {}
    if manifest.exists():
        for name in read(manifest):
            require((ROOT / name).exists(), f'Сначала восстанови {name} через restore')
    for p in media(project):
        sha = digest(p)
        files[p.relative_to(ROOT).as_posix()] = sha
        if not remote:
            paths[p] = sha
            continue
        key = prefix + sha
        if not exists(s3, bucket, key):
            s3.upload_file(str(p), bucket, key)
        require(s3.head_object(Bucket=bucket, Key=key)['ContentLength'] == p.stat().st_size,
                f'Размер в R2 отличается: {p}')
    if paths:
        transport.sync(project, paths)
    save(manifest, files)


def checkpoint(project, stage=False):
    """List the portable text state. Never stage media, secrets or temporary orders."""
    allowed = re.compile(
        r'(?:scenario\.md|plan\.md|credits\.txt|(?:production|media|delivery)\.json|'
        r'ch\d{2}/(?:brief\.md|storyboard\.json|voice/voice\.txt|stock/LICENSES\.txt|'
        r'anim/(?:[\w-]+/)*[\w-]+\.(?:ts|tsx|svg|json|md|py|css)))')
    paths = [p for p in sorted(project.rglob('*')) if p.is_file()
             and allowed.fullmatch(p.relative_to(project).as_posix())]
    for p in paths:
        require(p.resolve() == p and p.stat().st_size < 5_000_000 and '\\0' not in p.read_text(),
                'Проверьте файлы проекта')
        print(p.relative_to(ROOT))
    if stage:
        branch = subprocess.check_output(['git', 'branch', '--show-current'], cwd=ROOT, text=True).strip()
        require(branch == 'film/' + project.name, 'Нужна личная ветка film/' + project.name)
        subprocess.run(['git', 'add', '-f', '--', *paths], cwd=ROOT, check=True)
