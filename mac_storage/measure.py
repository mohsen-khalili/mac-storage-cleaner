"""Sizes, dates and lists of files. Read-only."""
import os
import re
import shutil
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor

from . import shell
from .config import cfg

DAY = 86400
POOL = ThreadPoolExecutor(8)
DATALESS = 0x40000000  # macOS flag: the file lives in iCloud and only its name is on this Mac
_sizes = {}


def forget_sizes():
    _sizes.clear()


def folder_kb(path):
    """Real space used on disk, as `du` counts it, without leaving this disk."""
    kb = _sizes.get(path)
    if kb is None:
        try:
            out = subprocess.run(["du", "-skx", path], capture_output=True, text=True, errors="replace").stdout
            kb = int(out.split()[0]) * cfg.scale if out.strip() else 0
        except (OSError, ValueError, IndexError):
            kb = 0
        _sizes[path] = kb
    return kb


def file_kb(st):
    return st.st_blocks * cfg.scale // 2


def size_kb(path):
    try:
        st = os.lstat(path)
    except OSError:
        return 0
    return folder_kb(path) if os.path.isdir(path) else file_kb(st)


def sizes(paths):
    return list(POOL.map(size_kb, paths))


def only_in_icloud(st):
    return bool(getattr(st, "st_flags", 0) & DATALESS) or (st.st_size > 0 and st.st_blocks == 0)


def mtime(path):
    try:
        return os.lstat(path).st_mtime
    except OSError:
        return 0


def days_since(ts):
    return max(0, int((time.time() - ts) / DAY))


def date(ts):
    return time.strftime("%Y-%m-%d", time.localtime(ts))


def human(kb):
    n = float(kb)
    for unit in ("KB", "MB", "GB"):
        if n < 1024:
            return f"{n:.0f} KB" if unit == "KB" else f"{n:.1f} {unit}"
        n /= 1024
    return f"{n:.1f} TB"


def version_key(text):
    """'34.0.0' -> (34, 0, 0), so that 9 sorts before 10."""
    return tuple(int(x) for x in re.findall(r"\d+", text)) or (0,)


def children(path):
    try:
        with os.scandir(path) as it:
            return sorted(e.path for e in it)
    except OSError:
        return []


def list_folder(path):
    """One folder's contents with sizes, biggest first."""
    folders, items = [], []
    try:
        with os.scandir(path) as it:
            for e in it:
                try:
                    if e.is_symlink():
                        continue
                    if e.is_dir():
                        folders.append(e.path)
                    else:
                        items.append({"name": e.name, "path": e.path, "kb": file_kb(e.stat()), "dir": False})
                except OSError:
                    continue
    except PermissionError:
        return {"path": path, "items": [], "kb": 0, "error": "macOS doesn't let this app look inside this folder."}
    except OSError as err:
        return {"path": path, "items": [], "kb": 0, "error": err.strerror or str(err)}
    items += [{"name": os.path.basename(p), "path": p, "kb": kb, "dir": True} for p, kb in zip(folders, sizes(folders))]
    items.sort(key=lambda i: -i["kb"])
    return {"path": path, "items": items, "kb": sum(i["kb"] for i in items)}


def disk():
    if cfg.demo:
        total, free = 494 * 1024 ** 2, 31 * 1024 ** 2
        return {"total": total, "used": total - free, "free": free}
    data = "/System/Volumes/Data"
    total, _, free = shutil.disk_usage(data if os.path.exists(data) else "/")
    return {"total": total // 1024, "used": (total - free) // 1024, "free": free // 1024}


def last_opened(app):
    """When macOS last saw this app opened, as a timestamp, or None if it doesn't know."""
    r = shell.run(["mdls", "-raw", "-name", "kMDItemLastUsedDate", app], timeout=15)
    m = re.match(r"\d{4}-\d\d-\d\d", r.out) if r.ok else None
    return time.mktime(time.strptime(m.group(), "%Y-%m-%d")) if m else None


def app_paths(roots=None):
    found = []
    for root in roots or cfg.app_roots:
        for p in children(root):
            if p.endswith(".app"):
                found.append(p)
            elif os.path.isdir(p) and not os.path.islink(p):  # folders such as Utilities or Setapp
                found += [c for c in children(p) if c.endswith(".app")]
    return found


def apps():
    paths = app_paths()
    rows = []
    for p, kb, used in zip(paths, sizes(paths), POOL.map(last_opened, paths)):
        rows.append({"name": os.path.basename(p)[:-4], "path": p, "kb": kb,
                     "last": date(used) if used else None, "old": bool(used and days_since(used) > 365)})
    return sorted(rows, key=lambda r: -r["kb"])


def find_big(min_mb, skip=()):
    """Files over min_mb in the home folder, as (path, stat). `skip` holds find patterns to leave out."""
    args = ["find", cfg.home, "-xdev"]
    for pattern in (cfg.path(".Trash"),) + tuple(skip):
        args += ["-path", pattern, "-prune", "-o"]
    args += ["-type", "f", "-size", f"+{int(min_mb * 1024 * 1024 / cfg.scale)}c", "-print0"]
    try:
        out = subprocess.run(args, capture_output=True, timeout=1800).stdout
    except (OSError, subprocess.TimeoutExpired):
        return []
    found = []
    for raw in out.split(b"\0"):
        if raw:
            path = os.fsdecode(raw)
            try:
                found.append((path, os.lstat(path)))
            except OSError:
                pass
    return found


def big_files():
    rows = []
    for path, st in find_big(500):
        days = days_since(max(st.st_atime, st.st_mtime))
        rows.append({"path": path, "name": os.path.basename(path), "kb": file_kb(st), "days": days, "old": days > 180})
    return sorted((r for r in rows if r["kb"]), key=lambda r: -r["kb"])[:100]
