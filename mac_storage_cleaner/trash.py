"""Moving things to the Trash, and every rule that can stop it.

The page never sends a path. While scanning, the app records each thing it suggests as an *offer*;
the page can only send back the ids of offers. Right before a move, everything is checked again.
"""
import hashlib
import os
import shutil
import subprocess
import threading

from .config import cfg
from .measure import only_in_icloud, size_kb

_offers = {}
_last_copies = {}  # file -> its duplicate that went to the Trash; the file itself must now stay
_lock = threading.Lock()
_moving = threading.Lock()

# Never moved, and never a parent of something moved. Relative to the home folder.
PROTECTED = [
    "", "Applications", "Desktop", "Documents", "Downloads", "Movies", "Music", "Pictures", "Public",
    "Library", "Library/Application Support", "Library/Caches", "Library/Containers", "Library/Group Containers",
    "Library/Developer", "Library/Developer/Xcode", "Library/Android", "Library/Android/sdk", "Library/Logs",
    "Library/Mobile Documents", "Library/Mobile Documents/com~apple~CloudDocs", ".android", ".android/avd",
]
# Nothing inside these is ever moved.
OFF_LIMITS = [
    ".ssh", ".gnupg", ".aws", ".kube", ".config", ".Trash", "Library/Keychains", "Library/Mail", "Library/Messages",
    "Library/Calendars", "Library/Preferences", "Library/Accounts", "Library/Cookies", "Library/Safari",
    "Library/Photos", "Library/CloudStorage",
]


class Offer:
    """Something the app may move to the Trash if the person says so.

    mode     "whole" moves the paths themselves, "contents" moves what is inside a folder and keeps the folder.
    keep     names inside a "contents" folder that stay.
    recheck  returns a sentence if the reason for the offer no longer holds.
    twin     for a duplicate: the identical file that stays.
    about    a function that returns more sections for the preview.
    """

    def __init__(self, path, mode="whole", also=(), keep=(), recheck=None, twin=None, about=None):
        self.path, self.mode, self.also, self.keep = path, mode, list(also), set(keep)
        self.recheck, self.twin, self.about = recheck, twin, about
        # Two tabs can suggest one path for different reasons. Each reason keeps its own checks, so its own id.
        reason = f"{mode}\0{path}\0{twin}\0{bool(recheck)}"
        self.id = hashlib.sha256(reason.encode(errors="surrogateescape")).hexdigest()[:16]
        self.mark = fingerprint(path) if mode == "whole" else None

    def targets(self):
        if self.mode == "contents":
            try:
                names = sorted(os.listdir(self.path))
            except OSError:
                return []
            return [os.path.join(self.path, n) for n in names if n not in self.keep and not n.startswith("com.apple.")]
        return [self.path] + [p for p in self.also if os.path.lexists(p)]


def fingerprint(path):
    """Tells whether a file is still the one we looked at. Folders change on their own, so those use `recheck`."""
    try:
        st = os.lstat(path)
    except OSError:
        return None
    return (st.st_ino,) if os.path.isdir(path) else (st.st_ino, st.st_mtime_ns, st.st_size)


def offer(path, **options):
    o = Offer(path, **options)
    with _lock:
        _offers[o.id] = o
    return o.id


def get(offer_id):
    return _offers.get(offer_id)


def reset():
    with _lock:
        _offers.clear()
        _last_copies.clear()


# ---------------------------------------------------------------- may this be moved?
def why_not(path):
    """A sentence saying why this path must stay, or None if it may be moved."""
    if not os.path.isabs(path) or os.path.normpath(path) != path:
        return "This is not a plain path."
    try:
        st = os.lstat(path)
    except OSError:
        return "It isn't there any more."
    if os.path.islink(path):
        return "This is a link to another place."
    # Follow links in the parent folders, so a linked folder can't lead outside the home folder.
    path = os.path.join(os.path.realpath(os.path.dirname(path)), os.path.basename(path))
    if any(is_inside(path, r) for r in cfg.app_roots) and path.endswith(".app"):
        return None
    if not is_inside(path, cfg.home):
        return "It is outside your home folder."
    if any(same_or_inside(cfg.path(p) if p else cfg.home, path) for p in PROTECTED + OFF_LIMITS):
        return "macOS or your apps need this folder."
    if any(is_inside(path, cfg.path(p)) for p in OFF_LIMITS):
        return "This folder is off limits."
    if os.path.isdir(path) and os.path.dirname(path) == cfg.home:
        return "Folders directly in your home folder are left alone."
    if any(part.endswith(".photoslibrary") for part in fold(path).split(os.sep)):
        return "It is part of a Photos library. Delete photos in Photos, or the library breaks."
    if st.st_dev != os.stat(cfg.home).st_dev:
        return "It is on another disk, where the Trash may not work."
    return None


def is_inside(path, folder):
    return fold(path).startswith(fold(folder).rstrip(os.sep) + os.sep)


def same_or_inside(path, folder):
    return fold(path) == fold(folder) or is_inside(path, folder)


def fold(path):
    """Macs usually treat 'library' and 'Library' as one folder, so compare without case."""
    return path.casefold()


def problem_with(o):
    """Is the offer still true? A sentence if not."""
    if o.mode == "contents":
        return None if os.path.isdir(o.path) and not os.path.islink(o.path) else "It isn't there any more."
    if fingerprint(o.path) is None:
        return "It isn't there any more."
    if fingerprint(o.path) != o.mark:
        return "It changed after the scan. Scan again to get a fresh suggestion."
    if any(same_or_inside(f, o.path) for f in _last_copies):
        return "Its duplicate is already in the Trash, so this is the last copy."
    if o.twin and not identical(o.path, o.twin):
        return "The other copy is gone or different now, so this one stays."
    return o.recheck() if o.recheck else None


def identical(a, b):
    try:
        sa, sb = os.lstat(a), os.lstat(b)
        if sa.st_size != sb.st_size or sa.st_ino == sb.st_ino or os.path.islink(b) or only_in_icloud(sb):
            return False
        with open(a, "rb") as fa, open(b, "rb") as fb:
            while True:
                x, y = fa.read(1 << 20), fb.read(1 << 20)
                if x != y:
                    return False
                if not x:
                    return True
    except OSError:
        return False


# ---------------------------------------------------------------- plan, then move
def plan(ids):
    """Exactly what `move` would do with these offers, without doing it."""
    steps = []
    for o in chosen(ids):
        problem = problem_with(o)
        targets = [] if problem else o.targets()
        blocked = [(t, why_not(t)) for t in targets]
        go = [t for t, no in blocked if not no]
        steps.append({
            "id": o.id, "path": o.path, "inside": o.mode == "contents", "count": len(go),
            "kb": sum(size_kb(t) for t in go),
            "stays": problem or (blocked[0][1] if blocked and not go else None),
        })
    return {"steps": steps, "kb": sum(s["kb"] for s in steps)}


def move(ids):
    with _moving:  # one move at a time, so two clicks can't take both copies of a file
        return _move(ids)


def _move(ids):
    results = []
    for o in chosen(ids):
        problem = problem_with(o)
        moved, failed = [], []
        for target in [] if problem else o.targets():
            no = why_not(target)
            if not no:
                no = send_to_trash(target)
            (failed.append(no) if no else moved.append(target))
        if o.twin and moved:
            _last_copies[o.twin] = o.path
        if moved and not failed:
            _offers.pop(o.id, None)
        results.append({"id": o.id, "path": o.path, "ok": not problem and not failed, "moved": len(moved),
                        "failed": len(failed), "message": problem or (failed[0] if failed else "")})
    return results


def chosen(ids):
    """Known offers only, each once, and nothing that sits inside another chosen one."""
    picked = list({i: _offers[i] for i in ids if i in _offers}.values())
    return [o for o in picked if not any(other is not o and is_inside(o.path, other.path) for other in picked)]


FINDER_SCRIPT = ["-e", "on run argv", "-e", 'tell application "Finder" to delete (POSIX file (item 1 of argv) as alias)',
                 "-e", "end run"]


def send_to_trash(path):
    """Ask Finder to move one item to the Trash. Returns an error sentence, or None when it worked."""
    if cfg.demo:
        return _demo_trash(path)
    try:
        r = subprocess.run(["osascript"] + FINDER_SCRIPT + [path], capture_output=True, text=True, errors="replace",
                           timeout=300)
    except (OSError, subprocess.TimeoutExpired):
        return "Finder didn't answer."
    if r.returncode == 0 and not os.path.lexists(path):
        return None
    if "-1743" in r.stderr:
        return ("macOS doesn't let this app use Finder yet. Allow it in System Settings, "
                "Privacy & Security, Automation, then try again.")
    return "Finder couldn't move it. It may be in use, or macOS protects it."


def _demo_trash(path):
    bin_ = cfg.path(".Trash")
    os.makedirs(bin_, exist_ok=True)
    name, n = os.path.basename(path), 1
    while os.path.lexists(os.path.join(bin_, name)):
        n += 1
        name = f"{os.path.basename(path)} {n}"
    shutil.move(path, os.path.join(bin_, name))
    return None
