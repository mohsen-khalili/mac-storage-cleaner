"""The Photos app's library: what fills it, and where in Photos to remove it. Only looks.

Photos keeps its own records of every file in the library, so moving one by hand would break it. trash.why_not
refuses everything in a library, and this tab makes no offers. The database is read from a private copy, because
Photos often has the real one open. Items in the Hidden album are never listed by name.
"""
import hashlib
import os
import shutil
import sqlite3
import subprocess
import tempfile

from . import shell
from .config import cfg
from .measure import children, date, days_since, file_kb, folder_kb, only_in_icloud

MB = 1024  # in KB
EPOCH = 978307200  # Photos counts seconds from 1 January 2001
SHOWN = 100
BIG_VIDEO, BIG_PHOTO = 100 * MB, 10 * MB
SCREENSHOT, SCREEN_RECORDING = 10, 103  # ZKINDSUBTYPE
SHARED_ALBUM, ELSEWHERE = 4, 10  # ZSAVEDASSETTYPE: these never have an original in the library
_listed = {}  # id -> (Photos' own id, path of the original)

# folder in the library, label, note
PARTS = [
    ("originals", "Originals", "Your photos and videos as they came in."),
    ("resources/renders", "Edited versions", "What your edits look like. Photos keeps the original too."),
    ("resources/derivatives", "Previews", "Smaller copies that Photos makes to show your library quickly."),
    ("scopes", "Shared with you", "Shared albums, and pictures from Messages."),
]

SHOW_IT = "Show in Photos opens the item there. Press Delete to remove it, and it goes to Recently Deleted."

QUERY = """SELECT a.ZFILENAME, x.ZORIGINALFILENAME, a.ZDATECREATED, a.ZKIND, a.ZKINDSUBTYPE, a.ZTRASHEDSTATE, a.ZHIDDEN,
                  a.ZSAVEDASSETTYPE
           FROM ZASSET a LEFT JOIN ZADDITIONALASSETATTRIBUTES x ON x.ZASSET = a.Z_PK"""


def libraries():
    """Photos libraries in the home folder: in and just below Pictures, and wherever Spotlight knows one."""
    near = children(cfg.path("Pictures"))
    found = near + [c for p in near if os.path.isdir(p) and not os.path.islink(p) and not is_library(p) for c in children(p)]
    r = shell.run(["mdfind", "-onlyin", cfg.home, "kMDItemFSName == '*.photoslibrary'"], timeout=20)
    found += r.out.splitlines() if r.ok else []
    trash = cfg.path(".Trash") + os.sep
    return sorted({p for p in found if is_library(p) and os.path.isdir(p) and not os.path.islink(p) and not p.startswith(trash)})


def is_library(path):
    return path.lower().endswith(".photoslibrary")


def report():
    rows = [look(path) for path in libraries()]
    return {"libraries": sorted(rows, key=lambda r: -r["kb"])}


def look(path):
    row = {"name": os.path.basename(path)[:-len(".photoslibrary")], "path": path, "kb": 0, "parts": [], "groups": [], "away": 0}
    try:
        os.listdir(path)
    except OSError:
        return dict(row, error="macOS doesn't let this app look inside this library.", locked=True)
    row["kb"] = folder_kb(path)
    for rel, label, note in PARTS:
        folder = os.path.join(path, *rel.split("/"))
        kb = folder_kb(folder) if os.path.isdir(folder) else 0
        if kb:
            row["parts"].append({"label": label, "note": note, "kb": kb})
    rest = row["kb"] - sum(p["kb"] for p in row["parts"])
    if rest > 0:
        row["parts"].append({"label": "Everything else", "note": "Photos' own records, such as albums, faces and search.", "kb": rest})
    try:
        assets = read_assets(path)
    except (OSError, sqlite3.Error):
        return dict(row, error="The list of photos couldn't be read, so you only see sizes. Quit Photos and look again.")
    row["groups"], row["away"] = sort_out(assets, sizes_on_disk(os.path.join(path, "originals")))
    return row


# ---------------------------------------------------------------- reading the library
def read_assets(library):
    source = os.path.join(library, "database", "Photos.sqlite")
    with tempfile.TemporaryDirectory(prefix="mac-storage-cleaner-") as place:
        copy = os.path.join(place, "Photos.sqlite")
        copy_database(source, copy)
        db = sqlite3.connect(copy)
        try:
            return db.execute(QUERY).fetchall()
        finally:
            db.close()


def copy_database(source, target):
    """Copies the database and its -wal file, which holds the newest changes. Both must be from the same moment."""
    for _ in range(3):
        before = moment(source)
        for end in ("", "-wal"):
            if os.path.lexists(target + end):
                os.remove(target + end)
            if os.path.exists(source + end):
                copy_file(source + end, target + end)
        if moment(source) == before:
            return
    raise OSError("Photos is changing its database")


def moment(source):
    marks = []
    for end in ("", "-wal"):
        try:
            st = os.stat(source + end)
            marks.append((st.st_mtime_ns, st.st_size))
        except FileNotFoundError:
            marks.append(None)
    return marks


def copy_file(source, target):
    if shell.run(["cp", "-c", source, target]).ok:  # on a Mac's own disk, such a copy takes no space
        return
    if shutil.disk_usage(os.path.dirname(target)).free < 3 * os.path.getsize(source):
        raise OSError("Not enough space for a copy")
    shutil.copyfile(source, target)


def sizes_on_disk(originals):
    """{id: (KB, path)}. A Live Photo or RAW pair is several files, such as ID.heic and ID_3.mov, and counts as one."""
    found = {}
    for folder in children(originals):
        try:
            with os.scandir(folder) as it:
                for e in it:
                    st = e.stat(follow_symlinks=False)
                    if e.is_file(follow_symlinks=False) and not only_in_icloud(st):
                        kb, main = found.get(key(e.name), (0, e.path))
                        found[key(e.name)] = (kb + file_kb(st), main if "_" in e.name else e.path)
        except OSError:
            continue
    return found


def key(filename):
    return os.path.splitext(filename or "")[0].split("_")[0].upper()


# ---------------------------------------------------------------- what is worth a look
def sort_out(assets, on_disk):
    """(groups for the page, how many items have their original only in iCloud)"""
    deleted, videos, pictures, recordings, screenshots, away = [], [], [], [], [], 0
    for filename, original, created, kind, subtype, trashed, hidden, saved in assets:
        kb, path = on_disk.get(key(filename), (None, None))
        if kb is None:
            away += not trashed and saved not in (SHARED_ALBUM, ELSEWHERE)
            continue
        item = {"name": None if hidden else original or filename, "kb": kb, "date": day(created)}
        if not hidden:
            item["id"] = remember(key(filename), path)
        if trashed:
            deleted.append(item)
        elif hidden:
            continue
        elif subtype == SCREEN_RECORDING:
            recordings.append(item)
        elif subtype == SCREENSHOT:
            if created is not None and days_since(created + EPOCH) > 30:
                screenshots.append(item)
        elif kind == 1 and kb >= BIG_VIDEO:
            videos.append(item)
        elif kind == 0 and kb >= BIG_PHOTO:
            pictures.append(item)
    groups = [
        group("deleted", "Recently Deleted", "You already deleted these. They still take space until Photos removes them, about 30 days after "
              "you deleted them.", "In Photos, open Recently Deleted in the sidebar and choose Delete All. That is for good.", deleted),
        group("videos", "Big videos", "Over 100 MB each. A few videos often take more space than thousands of photos.",
              SHOW_IT, videos),
        group("pictures", "Big photos", "Over 10 MB each. Often RAW files, panoramas and Live Photos.", SHOW_IT, pictures),
        group("recordings", "Screen recordings", "Often needed only once.",
              "In Photos, open Media Types in the sidebar, then Screen Recordings.", recordings),
        group("screenshots", "Old screenshots", "More than a month old.",
              "In Photos, open Media Types in the sidebar, then Screenshots.", screenshots),
    ]
    return [g for g in groups if g["count"]], away


def group(gid, title, why, how, items):
    items.sort(key=lambda i: -i["kb"])
    named = [i for i in items if i["name"]]
    return {"id": gid, "title": title, "why": why, "how": how, "count": len(items), "kb": sum(i["kb"] for i in items), "items": named[:SHOWN]}


def remember(uuid, path):
    item_id = "photo-" + hashlib.sha256(path.encode(errors="surrogateescape")).hexdigest()[:16]
    _listed[item_id] = (uuid, path)
    return item_id


def path_of(item_id):
    return _listed.get(item_id, (None, None))[1]


SHOW_SCRIPT = ["-e", "on run argv", "-e", 'tell application "Photos"', "-e", "activate",
               "-e", "spotlight media item id (item 1 of argv)", "-e", "end tell", "-e", "end run"]


def show(item_id):
    """Opens Photos at this item, where the person can delete it. Returns an error sentence, or None when it worked."""
    uuid = _listed.get(item_id, (None, None))[0]
    if not uuid:
        return "This photo is no longer in the list. Look again."
    if cfg.demo:
        return "The demo has no real photos to show."
    try:
        r = subprocess.run(["osascript"] + SHOW_SCRIPT + [uuid + "/L0/001"], capture_output=True, text=True, errors="replace", timeout=120)
    except (OSError, subprocess.TimeoutExpired):
        return "Photos didn't answer. Copy the name and search for it in Photos."
    if r.returncode == 0:
        return None
    if "-1743" in r.stderr:
        return "macOS doesn't let this app use Photos yet. Allow it in System Settings, Privacy & Security, Automation, then try again."
    return "Photos couldn't show it. It may have another library open. Copy the name and search for it in Photos."


def day(created):
    try:
        return date(created + EPOCH)
    except (TypeError, ValueError, OverflowError, OSError):  # no date, or one far outside the calendar
        return ""
