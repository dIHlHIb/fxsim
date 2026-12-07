"""Read-only checks for destination errors that precede a pending model refusal.

These observe the current namespace. A write-time fault or a subsequent change
to that namespace is only observable by the normal publisher.
"""
import errno
import os
import stat
import sys
import uuid
from pathlib import Path


def _fail(code, path, other=None):
    if other is None:
        raise OSError(code, os.strerror(code), os.fspath(path))
    raise OSError(code, os.strerror(code), os.fspath(path), None, os.fspath(other))


def unused_child(parent, prefix):
    # Only used to construct an in-memory request / diagnostic. Never created.
    while True:
        path = Path(parent) / (prefix + uuid.uuid4().hex[:8])
        if not os.path.lexists(path):
            return path


def _restricted(path, info, *, removing=True):
    names = ("UF_IMMUTABLE", "SF_IMMUTABLE")
    if removing:
        names += ("UF_APPEND", "SF_APPEND")
    mask = sum(getattr(stat, key, 0) for key in names)
    if getattr(info, "st_flags", 0) & mask:
        return True
    if sys.platform.startswith("linux") and (stat.S_ISDIR(info.st_mode) or stat.S_ISREG(info.st_mode)):
        import array
        import fcntl
        try:
            fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW)
        except OSError:
            return False
        try:
            flags = array.array("l", [0])
            # Linux FS_IOC_GETFLAGS = _IOR('f', 1, long)
            fcntl.ioctl(fd, 0x80006601 | (flags.itemsize << 16), flags)
            return bool(flags[0] & (0x30 if removing else 0x10))  # immutable / append-only
        except OSError:
            return False
        finally:
            os.close(fd)
    return False


def _writable(parent, error_path):
    info = os.stat(parent)
    if not stat.S_ISDIR(info.st_mode):
        _fail(errno.ENOTDIR, error_path)
    if os.statvfs(parent).f_flag & getattr(os, "ST_RDONLY", 1):
        _fail(errno.EROFS, error_path)
    if _restricted(os.path.realpath(parent), info, removing=False):
        _fail(errno.EPERM, error_path)
    if not os.access(parent, os.W_OK | os.X_OK):
        _fail(errno.EACCES, error_path)


def mkdirs(path, exist_ok=True):
    """Validate makedirs without creating even the first missing component."""
    path = os.fspath(path)
    if not path:
        _fail(errno.ENOENT, path)
    parent = os.path.dirname(os.path.abspath(path))
    if parent != os.path.abspath(path) and not os.path.exists(parent):
        try:
            mkdirs(parent)
        except FileExistsError:
            pass  # os.makedirs continues to the requested child in this case
    try:
        os.lstat(path)
    except FileNotFoundError:
        if os.path.lexists(parent) and not os.path.exists(parent):
            _fail(errno.ENOENT, path)
        if os.path.exists(parent):
            _writable(parent, path)
    else:
        if not exist_ok or not os.path.isdir(path):
            _fail(errno.EEXIST, path)


def new_entry(path, *, parent=None):
    if parent is None:
        parent = os.path.dirname(os.path.abspath(path))
    if os.path.exists(parent):
        _writable(parent, path)
    else:
        mkdirs(parent)


def write_slot(path):
    """Check a path the way the save step opens its summary staging file with 'w' (following the final link)."""
    try:
        info = os.stat(path)
    except FileNotFoundError:
        if os.path.islink(path) and not os.path.isdir(os.path.dirname(os.path.realpath(path))):
            _fail(errno.ENOENT, path)
        new_entry(path, parent=os.path.dirname(os.path.realpath(path)))
        return
    if stat.S_ISDIR(info.st_mode):
        _fail(errno.EISDIR, path)
    if _restricted(os.path.realpath(path), info):
        _fail(errno.EPERM, path)
    if os.statvfs(path).f_flag & getattr(os, "ST_RDONLY", 1):
        _fail(errno.EROFS, path)
    if not os.access(path, os.W_OK):
        _fail(errno.EACCES, path)


def replace_file(source, target):
    """rename replaces a symlink itself, including one pointing at a directory."""
    parent_path = os.path.dirname(os.path.abspath(target))
    try:
        parent = os.stat(parent_path)
    except FileNotFoundError:
        return  # a missing results directory would first be created by the save step
    if _restricted(os.path.realpath(parent_path), parent):
        _fail(errno.EPERM, source, target)
    if not os.access(parent_path, os.W_OK | os.X_OK):
        _fail(errno.EACCES, source, target)
    try:
        info = os.lstat(target)
    except FileNotFoundError:
        return
    if stat.S_ISDIR(info.st_mode):
        _fail(errno.EISDIR, source, target)
    if (_restricted(target, info) or
            (parent.st_mode & stat.S_ISVTX and os.geteuid() not in (0, info.st_uid, parent.st_uid))):
        _fail(errno.EPERM, source, target)


def rename_directory(source, target):
    if os.path.islink(target):
        _fail(errno.ENOTDIR, source, target)
