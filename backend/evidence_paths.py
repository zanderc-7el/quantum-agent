"""Locate persisted evidence without consulting the source computer's filesystem."""
from contextlib import closing
from functools import lru_cache
from pathlib import Path, PureWindowsPath
import sqlite3

from .common import APIError, checked_path


# Absolute paths written by the distributed eight-machine lab archive.  Only its
# measured/imported evidence subtrees have portable identities.  Never match a
# suffix against an arbitrary drive or a second project with a similar name.
ARCHIVE_ORIGIN = PureWindowsPath('D:/豆包/量子/quantum-control-platform')
ARCHIVE_TREES = {'runs', 'imports', 'report_exports', 'science_compiles', 'calibrations'}


@lru_cache(maxsize=64)
def _prior_mounts(root):
    # The offline report exporter can run before the controller on a new machine.
    db = checked_path(root / 'data/platform.sqlite', parent=root)
    if not db.is_file():
        return ()
    with closing(sqlite3.connect(db.as_uri() + '?mode=ro', uri=True)) as conn:
        found = conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='platform_evidence_mounts'").fetchone()
        if not found:
            return ()
        return tuple(PureWindowsPath(row[0]) for row in conn.execute('SELECT path FROM platform_evidence_mounts'))


def _archive_suffix(source, origins):
    for origin in origins:
        if source.is_relative_to(origin):
            parts = source.relative_to(origin).parts
            if len(parts) >= 2 and parts[0].lower() == 'data' and parts[1].lower() in ARCHIVE_TREES:
                return Path(*parts)
    return None


def record_evidence_mount(db, root):
    """Refresh mutable registry locators after a move, preserving evidence and source metadata."""
    current = checked_path(root)
    db.execute('CREATE TABLE IF NOT EXISTS platform_evidence_mounts(path TEXT PRIMARY KEY)')
    last = db.execute("SELECT value FROM platform_meta WHERE key='evidence_current_root'").fetchone()
    if last and Path(last[0]) == current:
        return
    previous = [ARCHIVE_ORIGIN, *(PureWindowsPath(row[0]) for row in db.execute('SELECT path FROM platform_evidence_mounts'))]
    if PureWindowsPath(current) != ARCHIVE_ORIGIN or last:
        changed = []
        for identifier, stored in db.execute('SELECT id,path FROM platform_artifacts'):
            source = PureWindowsPath(stored)
            if not source.anchor or Path(stored).is_relative_to(current):
                continue
            try:
                relative = evidence_relative_path(current, stored, prior_mounts=previous)
            except APIError:
                continue
            target = checked_path(current / relative, parent=current)
            changed.append((str(target), identifier))
        db.executemany('UPDATE platform_artifacts SET path=? WHERE id=?', changed)
    db.execute('INSERT OR IGNORE INTO platform_evidence_mounts VALUES(?)', (str(current),))
    db.execute("INSERT OR REPLACE INTO platform_meta VALUES('evidence_current_root',?)", (str(current),))
    _prior_mounts.cache_clear()


def evidence_relative_path(root, value, *, prior_mounts=None):
    """Lexical project identity for a stored path. No access to the old path."""
    def reject():
        raise APIError('PATH_OUTSIDE_ROOT', '证据路径超出项目归档目录', 403)

    if not isinstance(value, (str, Path)) or not str(value).strip():
        reject()
    source = PureWindowsPath(value)
    # Reject traversal, device/UNC names, AD streams, and ambiguous Windows names.
    parts = source.parts[1:] if source.anchor else source.parts
    if (str(value).replace('\\', '/').startswith('//') or not parts
            or any(part in ('.', '..') or ':' in part or part.endswith(('.', ' '))
                   or PureWindowsPath(part).is_reserved() for part in parts)):
        reject()
    current = Path(root).absolute()
    native = Path(value)
    if native.is_absolute() and native.is_relative_to(current):
        return native.relative_to(current)
    if source.anchor or native.is_absolute():
        relative = _archive_suffix(source, (ARCHIVE_ORIGIN,))
        if relative is None:
            relative = _archive_suffix(source, prior_mounts if prior_mounts is not None else _prior_mounts(current))
        if relative is not None:
            return relative
        reject()
    return Path(*parts)


def evidence_path(root, value, *, parent=None):
    relative = evidence_relative_path(root, value)
    path = checked_path(Path(root) / relative, parent=root)
    if parent is not None and not path.is_relative_to(checked_path(parent, parent=root)):
        raise APIError('PATH_OUTSIDE_ROOT', '证据路径不属于本次操作', 403)
    return path
