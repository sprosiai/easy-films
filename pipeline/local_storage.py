"""Хранилище локальных копий с проверкой контрольных сумм."""
import shutil
from pathlib import Path
from tempfile import TemporaryDirectory

from .common import ROOT, digest, require


def sync(project, paths, restore=False):
    folder = ROOT / 'backups' / project.name
    require(folder.resolve() == folder, 'Проверьте путь резервной копии')
    folder.mkdir(parents=True, exist_ok=True)
    for path, sha in paths.items():
        blob = folder / sha
        src, dst = (blob, path) if restore else (path, blob)
        require(not src.is_symlink() and not dst.is_symlink(), 'Проверьте путь медиа')
        if dst.exists():
            require(digest(dst) == sha, 'Контрольная сумма копии отличается')
            continue
        dst.parent.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(dir=dst.parent) as tmp:
            staged = shutil.copyfile(src, Path(tmp) / 'media')
            require(digest(staged) == sha, 'Повреждена резервная копия')
            staged.replace(dst)
