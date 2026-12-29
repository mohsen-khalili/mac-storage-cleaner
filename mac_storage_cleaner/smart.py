"""The Smart tab: works out what you probably don't need, and says why.

Each check returns findings. A finding has a title, a reason in plain words, how sure the app is
("high", "medium" or "low") and its items, each with its own reason. Nothing is ticked for the
person, and everything goes through the same offers and rules as the rest of the app.
"""
import glob
import hashlib
import os
import plistlib
import re
import threading

from . import android, docker, projects, shell, trash
from .config import cfg
from .junk import INSTALLERS, NOT_JUST_CACHE, TOOLS
from .measure import (app_paths, children, date, days_since, file_kb, find_big, forget_sizes, last_opened, mtime,
                      only_in_icloud, size_kb, sizes, version_key)

MB = 1024  # in KB


def finding(fid, title, why, sure, items, **more):
    items = sorted((i for i in items if i["kb"] > 0), key=lambda i: -i["kb"])
    return dict({"id": fid, "title": title, "why": why, "sure": sure, "items": items}, **more)


def suggest(path, kb, detail, **offer_options):
    return {"path": path, "kb": kb, "detail": detail, "offer": offer_options}


def suggest_all(pairs, min_kb=1):
    """[(path, detail, offer options)] -> items, measured in parallel."""
    return [suggest(p, kb, d, **o) for (p, d, o), kb in zip(pairs, sizes([p for p, _, _ in pairs])) if kb >= min_kb]


def plain(name):
    return re.sub(r"[^a-z0-9]", "", name.lower())


# ---------------------------------------------------------------- forgotten projects
STALE_DAYS = 60


def forgotten_projects(ctx):
    idle = projects.days_idle(ctx["projects"])
    pairs = []
    for p in ctx["projects"]:
        if idle[p.root] >= STALE_DAYS:
            for path, kind in projects.rebuildable(p):
                pairs.append((path, f"{p.name}: {kind}, project untouched for {idle[p.root]} days", {"recheck": still_idle(p.root)}))
    items = suggest_all(pairs, 5 * MB)
    return [finding("projects", "Forgotten projects",
                    "Nobody has edited these projects for two months or more, but their downloaded libraries and build files "
                    "are still here. Your code stays. The next install or build makes these folders again.", "high", items)]


def still_idle(root):
    return lambda: "Someone worked on this project after the scan." if projects.idle(root) < STALE_DAYS else None


# ---------------------------------------------------------------- installers
def installers(ctx):
    names = {plain(os.path.basename(a)[:-4]): os.path.basename(a)[:-4] for a in ctx["apps"]}
    names = {k: v for k, v in names.items() if len(k) >= 4}
    used, old = [], []
    for path in children(cfg.path("Downloads")):
        low = path.lower()
        try:
            st = os.lstat(path)
        except OSError:
            continue
        if not low.endswith(INSTALLERS) or not os.path.isfile(path) or os.path.islink(path) or only_in_icloud(st):
            continue
        kb, days = file_kb(st), days_since(st.st_mtime)
        app = next((names[n] for n in sorted(names, key=len, reverse=True) if plain(os.path.basename(path)).startswith(n)), None)
        if app and low.endswith((".dmg", ".pkg", ".xip")):
            used.append(suggest(path, kb, f"{app} is already in your Applications folder"))
        elif days > 30 and (kb > 50 * MB or not low.endswith(".zip")):
            old.append(suggest(path, kb, f"Downloaded {days} days ago"))
    return [finding("installers", "Installers for apps you already have",
                    "The app is installed, so its installer has done its job. You can always download it again.", "high", used),
            finding("archives", "Old installers and archives",
                    "These have been in Downloads for more than a month. Check that you don't need what is inside.", "medium", old)]


# ---------------------------------------------------------------- duplicates
# Folders that look like one file in Finder. What is inside belongs together.
BUNDLES = {".app", ".bundle", ".framework", ".photoslibrary", ".musiclibrary", ".tvlibrary", ".imovielibrary", ".fcpbundle",
           ".logicx", ".band", ".pvm", ".utm", ".vmwarevm", ".sparsebundle", ".lrdata", ".lrlibrary", ".pages", ".numbers",
           ".key", ".rtfd", ".xcodeproj", ".xcarchive", ".scriv", ".dtbase2", ".aplibrary"}


def duplicates(ctx):
    by_size = {}
    for name in ("Downloads", "Desktop", "Documents", "Movies", "Music", "Pictures"):
        for here, folders, files in os.walk(cfg.path(name)):
            if ".git" in folders or projects.MARKERS & set(files):  # copies inside code projects are there on purpose
                folders[:] = []
                continue
            folders[:] = [d for d in folders if not d.startswith(".") and os.path.splitext(d)[1].lower() not in BUNDLES]
            for f in files:
                path = os.path.join(here, f)
                try:
                    st = os.lstat(path)
                except OSError:
                    continue
                if st.st_size * cfg.scale >= 2 * 1024 * 1024 and os.path.isfile(path) and not os.path.islink(path) \
                        and not only_in_icloud(st):  # reading an iCloud-only file would download it
                    by_size.setdefault(st.st_size, {})[(st.st_dev, st.st_ino)] = path  # hard links are one file
    downloads, elsewhere = [], []
    for same_size in by_size.values():
        for group in equal_groups(list(same_size.values())):
            group.sort(key=lambda p: (in_downloads(p), looks_like_copy(p), mtime(p), p))
            stays = group[0]
            for p in group[1:]:
                entry = suggest(p, size_kb(p), f"Same as {cfg.short(stays)}", twin=stays)
                (downloads if in_downloads(p) else elsewhere).append(entry)
    why = "Each file matches another one byte for byte. The other copy stays, and the app compares both again before it moves anything."
    return [finding("copies", "Extra copies in Downloads", why, "high", downloads),
            finding("duplicates", "The same file in two places", why + " Check that you don't want it in both folders.", "medium", elsewhere)]


def in_downloads(path):
    return path.startswith(cfg.path("Downloads") + os.sep)


def looks_like_copy(path):
    return bool(re.search(r"( copy( \d+)?| \(\d+\)| \d)$", os.path.splitext(os.path.basename(path))[0]))


def equal_groups(paths):
    """Groups of files with the same contents: first by their start, then by all of it."""
    groups = [paths]
    for limit in (256 * 1024, None):
        smaller = []
        for g in groups:
            by_hash = {}
            for p in g if len(g) > 1 else []:
                by_hash.setdefault(digest(p, limit), []).append(p)
            smaller += [same for h, same in by_hash.items() if h and len(same) > 1]
        groups = smaller
    return groups


def digest(path, limit=None):
    h = hashlib.sha256()
    try:
        with open(path, "rb") as f:
            if limit:
                h.update(f.read(limit))
            else:
                for chunk in iter(lambda: f.read(1 << 22), b""):
                    h.update(chunk)
    except OSError:
        return None
    return h.hexdigest()


# ---------------------------------------------------------------- old versions
def old_versions(ctx):
    return [old_ides(), old_extensions(), old_gradle(), old_runtimes()]


def older_than_newest(entries, keep=1):
    """[(version, path)] -> (the ones to drop, the newest version). Paths of the same version count once."""
    versions = sorted({v for v, _ in entries}, key=version_key)
    kept = set(versions[-keep:])
    return [(v, p) for v, p in entries if v not in kept], versions[-1]


def old_ides():
    groups = {}
    for place in ("Caches", "Application Support", "Logs"):
        for vendor in ("JetBrains", "Google"):
            for path in children(os.path.join(cfg.lib, place, vendor)):
                m = re.match(r"^([A-Za-z]+?)(\d{4}\.\d+(?:\.\d+)?)$", os.path.basename(path))
                if m:
                    groups.setdefault(m.group(1), []).append((m.group(2), path))
    pairs = []
    for product, entries in groups.items():
        old, newest = older_than_newest(entries)
        busy = {v for v, p in old if days_since(newest_inside(p)) < STALE_DAYS}  # some people run two versions
        pairs += [(p, f"{product} {v}, you now have {newest}", {}) for v, p in old if v not in busy]
    return finding("ides", "Leftovers of old IDE versions",
                   "Each big update of IntelliJ, WebStorm, Android Studio and others starts new folders and leaves the old ones. "
                   "They hold the old version's caches, settings and Local History.", "medium", suggest_all(pairs))


def newest_inside(folder):
    return max([mtime(folder)] + [mtime(p) for p in children(folder)])


def old_extensions():
    groups = {}
    for editor in (".vscode", ".cursor", ".vscode-insiders"):
        for path in children(cfg.path(editor, "extensions")):
            m = re.match(r"^(.+?)-(\d+\.\d+\.\d+)(.*)$", os.path.basename(path))
            if m and os.path.isdir(path):
                groups.setdefault((editor, m.group(1), m.group(3)), []).append((m.group(2), path))
    pairs = []
    for (_, name, _), entries in groups.items():
        old, newest = older_than_newest(entries)
        pairs += [(p, f"{name} {v}, version {newest} is installed", {}) for v, p in old]
    return finding("extensions", "Old copies of editor extensions",
                   "VS Code and Cursor can keep the old copy after an extension updates. Only the newest one is used.",
                   "high", suggest_all(pairs))


def old_gradle():
    pairs = []
    dists = [(os.path.basename(p), p) for p in glob.glob(cfg.path(".gradle", "wrapper", "dists", "gradle-*"))]
    caches = [(os.path.basename(p), p) for p in children(cfg.path(".gradle", "caches")) if re.match(r"^\d+\.\d+", os.path.basename(p))]
    for entries, what in ((dists, "A full copy of Gradle"), (caches, "Cache of an old Gradle version")):
        if entries:
            pairs += [(p, what, {}) for _, p in older_than_newest(entries, keep=2)[0]]
    return finding("gradle", "Old Gradle versions",
                   "Gradle downloads a full copy of itself for every version a project asks for. The two newest stay. "
                   "An old project downloads its version again if you build it.", "high", suggest_all(pairs))


def old_runtimes():
    pairs = []
    default = android.read(cfg.path(".nvm", "alias", "default")).strip().lstrip("v")
    by_major = {}
    for path in children(cfg.path(".nvm", "versions", "node")):
        by_major.setdefault(version_key(os.path.basename(path))[0], []).append((os.path.basename(path), path))
    for entries in by_major.values():
        old, newest = older_than_newest(entries)
        pairs += [(p, f"Node {v}, {newest} is installed. Its global packages go too", {}) for v, p in old
                  if not (default and v.lstrip("v").startswith(default))]
    jdks = {}
    for folder in (os.path.join(cfg.lib, "Java", "JavaVirtualMachines"), cfg.path(".jdks")):
        for path in children(folder):
            m = re.match(r"^([a-z-]*?)[-_]?((\d+)[\d._+]*)", os.path.basename(path), re.I)
            if m and os.path.isdir(path):
                major = version_key(m.group(2))[1] if m.group(3) == "1" and len(version_key(m.group(2))) > 1 else int(m.group(3))
                jdks.setdefault((m.group(1), major), []).append((m.group(2), path))
    for (_, major), entries in jdks.items():
        old, newest = older_than_newest(entries)
        pairs += [(p, f"Java {major}, build {v}. The newer build {newest} is installed", {}) for v, p in old]
    return finding("runtimes", "Old Node and Java versions",
                   "A newer version of the same line is installed. Keep one if a project asks for that exact version.",
                   "medium", suggest_all(pairs))


# ---------------------------------------------------------------- Android
def android_leftovers(ctx):
    rep = android.report(ctx["projects"])
    unused, maybe, emulators = [], [], []
    for r in android.suggestions(rep):
        item = suggest(r["path"], r["kb"], f"{r['name']}: {r['why']}", recheck=r["recheck"], also=r.get("also", ()),
                       about=lambda: android.table(rep))
        (emulators if r["kind"] == "emulator" else unused if r["safety"] == "SAFE" else maybe).append(item)
    return [finding("android", "Android SDK versions nothing uses",
                    "I read the build files of your Android projects and the settings of your emulators. None of them needs these. "
                    "Android Studio can download any version again.", "high", unused),
            finding("android-old", "Android SDK versions only old projects use",
                    "An old project or emulator still names these. If you open it again, Android Studio downloads them again.",
                    "medium", maybe),
            finding("emulators", "Emulators you don't start",
                    "Each emulator keeps a whole phone's storage. The apps and data inside go with it.", "low", emulators)]


# ---------------------------------------------------------------- what deleted apps left behind
def orphans(ctx):
    ids = {i.lower() for i in ctx["apps"].values() if i}
    pairs = []
    for path in children(os.path.join(cfg.lib, "Containers")):
        bid = os.path.basename(path)
        low = bid.lower()
        if low.startswith("com.apple.") or not re.match(r"^[a-z0-9-]+(\.[a-z0-9_-]+){2,}$", low) or not os.path.isdir(path):
            continue
        maker = ".".join(low.split(".")[:2])
        if any(i == low or i.startswith(maker + ".") for i in ids):  # the same maker still has an app here
            continue
        if days_since(newest_inside(path)) < 30 or not nowhere_on_this_mac(bid):
            continue
        pairs.append((path, f"No app called {bid} is installed", {"recheck": still_orphan(bid)}))
    return [finding("orphans", "Data of apps you removed",
                    "Dragging an app to the Trash leaves its data folder behind. macOS can't find these apps on your Mac any more. "
                    "The folder may hold documents you made in the app, so look first.", "medium", suggest_all(pairs, 20 * MB))]


def nowhere_on_this_mac(bid):
    r = shell.run(["mdfind", f"kMDItemCFBundleIdentifier == '{bid}'"], timeout=20)
    return r.ok and not r.out


def still_orphan(bid):
    return lambda: None if nowhere_on_this_mac(bid) else "An app that uses this folder is installed now."


# ---------------------------------------------------------------- apps, big files, screenshots, backups, machines
def unused_apps(ctx):
    pairs = []
    known = 0
    for path in app_paths():
        bid = ctx["apps"].get(path) or ""
        if bid.startswith("com.apple."):
            continue
        used = last_opened(path)
        known += bool(used)
        if used and days_since(used) > 365:
            pairs.append((path, f"Last opened {date(used)}", {}))
        elif not used and days_since(os.lstat(path).st_ctime) > 365:
            pairs.append((path, "macOS has no record of you opening it", {}))
    # If macOS knows no dates at all, its search index is off, and "never opened" would mean nothing.
    return [finding("apps", "Apps you haven't opened for a year",
                    "Settings stay behind, so an app you install again usually remembers you. "
                    "Check that you still have the licence of a paid app.", "low", suggest_all(pairs, 150 * MB) if known else [])]


def forgotten_files(ctx):
    items = []
    for path, st in ctx["big"]:
        days = days_since(max(st.st_atime, st.st_mtime))
        if days >= 180:
            items.append(suggest(path, file_kb(st), f"Not opened for {days} days"))
    return [finding("bigfiles", "Big files you may have forgotten",
                    "Over 300 MB each and not opened for six months. Moving the ones you want to an external disk frees the same space.",
                    "low", items)]


def screenshots(ctx):
    pairs = [(p, f"{days_since(mtime(p))} days old", {}) for p in children(cfg.path("Desktop"))
             if re.match(r"^(Screenshot|Screen Shot|Screen Recording|CleanShot) ", os.path.basename(p))
             and os.path.isfile(p) and days_since(mtime(p)) > 30]
    return [finding("screenshots", "Old screenshots and screen recordings",
                    "They have been on your Desktop for more than a month. Recordings take the most.", "medium", suggest_all(pairs))]


def device_backups(ctx):
    pairs = []
    for path in children(os.path.join(cfg.lib, "Application Support", "MobileSync", "Backup")):
        name, when = "iPhone or iPad", mtime(path)
        try:
            with open(os.path.join(path, "Info.plist"), "rb") as f:
                info = plistlib.load(f)
            name = str(info.get("Device Name", name))
            when = info["Last Backup Date"].timestamp()
        except Exception:  # a damaged or missing file: the folder's date will do
            pass
        if days_since(when) > 120:
            pairs.append((path, f"{name}, last backup {date(when)}", {}))
    return [finding("backups", "Old iPhone and iPad backups",
                    "Not updated for four months. Make sure the device is backed up to iCloud, or that you no longer need it.",
                    "low", suggest_all(pairs))]


MACHINES = [("Parallels", ".pvm"), ("Documents/Parallels", ".pvm"), ("Virtual Machines.localized", ".vmwarevm"),
            ("Library/Containers/com.utmapp.UTM/Data/Documents", ".utm")]


def machines(ctx):
    pairs = []
    for folder, ext in MACHINES:
        for path in children(cfg.path(*folder.split("/"))):
            if path.endswith(ext) and days_since(newest_inside(path)) > STALE_DAYS:
                pairs.append((path, f"Not started for {days_since(newest_inside(path))} days", {"recheck": still_off(path)}))
    return [finding("machines", "Virtual machines you don't start",
                    "Everything inside the machine goes with it, files included.", "low", suggest_all(pairs))]


def still_off(path):
    return lambda: "This machine was started after the scan." if days_since(newest_inside(path)) <= STALE_DAYS else None


# ---------------------------------------------------------------- caches and tools
def caches(ctx):
    makers = {bid: os.path.basename(path)[:-4] for path, bid in ctx["apps"].items() if bid}

    def whose(folder):  # tools name their folder after themselves, apps use an id such as com.maker.app
        return makers.get(folder, folder if "." not in folder else "an app")

    pairs = [(p, f"Cache of {whose(os.path.basename(p))}", {}) for p in children(os.path.join(cfg.lib, "Caches"))
             if os.path.isdir(p) and not os.path.islink(p) and os.path.basename(p) not in NOT_JUST_CACHE
             and not os.path.basename(p).startswith("com.apple.") and os.path.basename(p) != "CloudKit"]
    for rel, what in (("Library/Caches/Google/Chrome", "Chrome cache"), ("Library/Developer/Xcode/DerivedData", "Xcode build files"),
                      ("Library/Developer/Xcode/iOS DeviceSupport", "Comes back when you connect a device"),
                      ("Library/Developer/CoreSimulator/Caches", "Simulator cache"), (".gradle/caches/build-cache-1", "Gradle build cache"),
                      ("Library/Application Support/Code/Cache", "VS Code cache"),
                      ("Library/Application Support/Code/CachedData", "Data of old VS Code versions"),
                      ("Library/Application Support/Slack/Cache", "Slack cache")):
        path = cfg.path(*rel.split("/"))
        if os.path.isdir(path) and not os.path.islink(path):
            pairs.append((path, what, {}))
    return [finding("caches", "Caches that come back on their own",
                    "Apps keep these to run faster and make them again when needed. Quit the app first. Its next start may be slower.",
                    "high", suggest_all(pairs, 30 * MB))]


def tools(ctx):
    out = []
    for row in docker.rows():
        if row.get("cmd") and row["kb"] > 500 * MB:
            out.append(finding("docker-" + row["preview"], "Docker: " + row["label"].split(" ", 2)[2], row["note"], "medium",
                               [], cmd=row["cmd"], preview=row["preview"], kb=row["kb"]))
    for label, rel, _, note, cmd, _ in TOOLS:
        kb = size_kb(cfg.path(*rel.split("/"))) if os.path.isdir(cfg.path(*rel.split("/"))) else 0
        if kb > 500 * MB:
            out.append(finding("tool-" + label, label, note + " The size is the whole folder, so you may get less back.", "medium",
                               [], cmd=cmd, preview="tool-" + label, kb=kb))
    snapshots = shell.run(["tmutil", "listlocalsnapshots", "/"], timeout=20)
    count = snapshots.out.count("com.apple.TimeMachine") if snapshots.ok else 0
    if count:
        out.append(finding("snapshots", f"{count} Time Machine snapshot{'s' * (count > 1)} on this disk",
                           "They are part of “System Data”. macOS removes them when space runs low, so you rarely need to. "
                           "I can't see their size.", "low", [], cmd="tmutil thinlocalsnapshots / 999999999999 4", kb=0))
    return out


# ---------------------------------------------------------------- the scan
def read_apps(ctx):
    """{path: bundle id} of every installed app."""
    for path in app_paths(cfg.app_roots):
        try:
            with open(os.path.join(path, "Contents", "Info.plist"), "rb") as f:
                ctx["apps"][path] = plistlib.load(f).get("CFBundleIdentifier")
        except Exception:  # unreadable or damaged: the app still counts by its name
            ctx["apps"][path] = None
    return []


def read_projects(ctx):
    ctx["projects"] = projects.scan()
    return []


def read_big_files(ctx):
    """Runs before the check for copies, because reading a file can make it look recently used."""
    skip = [cfg.lib, cfg.path(".*")] + ["*" + ext for ext in sorted(BUNDLES)]
    ctx["big"] = find_big(300, skip)
    return []


# A path is suggested once. When two checks find the same thing, the earlier one keeps it.
CHECKS = [
    ("Reading which apps you have", read_apps),
    ("Finding your code projects", read_projects),
    ("Searching for big files", read_big_files),
    ("Looking for projects you left behind", forgotten_projects),
    ("Matching installers with installed apps", installers),
    ("Comparing files to find copies", duplicates),
    ("Looking for old versions of tools", old_versions),
    ("Checking which Android versions you use", android_leftovers),
    ("Looking for data of removed apps", orphans),
    ("Measuring caches", caches),
    ("Asking Docker and other tools", tools),
    ("Checking device backups", device_backups),
    ("Checking virtual machines", machines),
    ("Looking at old screenshots", screenshots),
    ("Checking when you last opened each app", unused_apps),
    ("Picking big files you may have forgotten", forgotten_files),
]

_state = {"running": False, "done": False, "steps": [], "findings": []}
_lock = threading.Lock()


def status():
    with _lock:
        return {"running": _state["running"], "done": _state["done"], "steps": [dict(s) for s in _state["steps"]],
                "findings": list(_state["findings"])}


def start():
    with _lock:
        if _state["running"]:
            return
        _state.update(running=True, done=False, findings=[], steps=[{"name": n, "status": "wait"} for n, _ in CHECKS])
    threading.Thread(target=run, daemon=True).start()


def run():
    forget_sizes()
    ctx = {"apps": {}, "projects": [], "big": []}
    taken, staying = set(), set()
    for step, (_, check) in zip(_state["steps"], CHECKS):
        step["status"] = "run"
        try:
            for f in check(ctx):
                f = settle(f, taken, staying)
                if f:
                    with _lock:
                        _state["findings"].append(f)
            step["status"] = "ok"
        except Exception as err:  # one failed check must not lose the others
            step.update(status="failed", error=f"{type(err).__name__}: {err}")
    with _lock:
        _state.update(running=False, done=True)


def settle(f, taken, staying):
    """Drops what another check already suggested or needs to stay, then registers the rest as offers."""
    items = []
    for i in f["items"]:
        path, twin = i["path"], i["offer"].get("twin")
        clash = any(path == t or trash.is_inside(path, t) or trash.is_inside(t, path) for t in taken)
        if clash or path in staying or (twin and twin in taken) or trash.why_not(path):
            continue
        items.append(i)
        taken.add(path)
        if twin:
            staying.add(twin)
    f["items"] = [{"path": i["path"], "kb": i["kb"], "detail": i["detail"] + ".", "id": trash.offer(i["path"], **i["offer"])}
                  for i in items]
    f["kb"] = f.get("kb", 0) if f.get("cmd") else sum(i["kb"] for i in items)
    return f if f["items"] or f.get("cmd") else None


def forget(ids):
    """Takes moved items out of the results, so the page and the totals stay true."""
    with _lock:
        for f in _state["findings"]:
            f["items"] = [i for i in f["items"] if i["id"] not in ids]
            if not f.get("cmd"):
                f["kb"] = sum(i["kb"] for i in f["items"])
        _state["findings"] = [f for f in _state["findings"] if f["items"] or f.get("cmd")]
    return status()
