"""Photos and videos that are ordinary files in the home folder, biggest first, and small pictures of them.

What is inside a Photos library is not in this list: see photos.py.
"""
import base64
import os
import tempfile
import threading

from . import photos, projects, shell, trash
from .config import cfg
from .measure import children, date, file_kb, only_in_icloud
from .smart import BUNDLES

PICTURES = {".jpg", ".jpeg", ".png", ".heic", ".heif", ".gif", ".tif", ".tiff", ".bmp", ".webp", ".avif", ".psd", ".dng", ".raw",
            ".cr2", ".cr3", ".nef", ".arw", ".raf", ".orf", ".rw2"}
VIDEOS = {".mov", ".mp4", ".m4v", ".avi", ".mkv", ".webm", ".mpg", ".mpeg", ".mts", ".m2ts", ".3gp", ".wmv", ".flv", ".insv"}
SMALLEST = 1024  # KB
SHOWN = 500
_few = threading.Semaphore(4)  # small pictures made at the same time


def kind(path):
    ext = os.path.splitext(path)[1].lower()
    return "photo" if ext in PICTURES else "video" if ext in VIDEOS else None


def files():
    found = []
    for here, folders, names in os.walk(cfg.home):
        if here == cfg.home:
            folders[:] = [d for d in folders if d not in ("Library", "Applications")]
        elif ".git" in folders or projects.MARKERS & set(names):  # pictures in a code project belong to its code
            folders[:] = []
            continue
        folders[:] = [d for d in folders if not d.startswith(".") and os.path.splitext(d)[1].lower() not in BUNDLES]
        for name in names:
            path = os.path.join(here, name)
            what = kind(name)
            if not what or name.startswith("."):
                continue
            try:
                st = os.lstat(path)
            except OSError:
                continue
            if file_kb(st) >= SMALLEST and not only_in_icloud(st) and not trash.why_not(path):
                found.append((file_kb(st), path, what, st.st_mtime))
    found.sort(key=lambda f: (-f[0], f[1]))
    # Each kind has its own limit, so that many videos can't push every photo off the page.
    shown = [f for what in ("photo", "video") for f in [g for g in found if g[2] == what][:SHOWN]]
    return {"count": len(found), "kb": sum(f[0] for f in found), "items": [
        {"id": trash.offer(path), "path": path, "kb": kb, "kind": what, "date": date(changed)}
        for kb, path, what, changed in sorted(shown, key=lambda f: (-f[0], f[1]))]}


def picture(item_id, big=False):
    """A small picture of something the app listed, as a data: address, or None. The page sends an id, never a path."""
    offer = trash.get(item_id)
    path = offer.path if offer else photos.path_of(item_id)
    if not path or not kind(path):
        return None
    try:
        if only_in_icloud(os.lstat(path)):  # looking would download it
            return None
    except OSError:
        return None
    with _few, tempfile.TemporaryDirectory(prefix="mac-storage-cleaner-") as place:
        # Quick Look, the part of macOS that shows files in Finder. It knows HEIC, RAW and videos.
        shell.run(["qlmanage", "-t", "-s", "1200" if big else "200", "-o", place, path], timeout=20)
        for made in children(place):
            with open(made, "rb") as f:
                return "data:image/png;base64," + base64.b64encode(f.read()).decode()
    return None
