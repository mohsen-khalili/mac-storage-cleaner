"""The Junk tab: well-known places where leftovers pile up."""
import os

from . import android, docker, projects, trash
from .config import cfg
from .measure import children, file_kb, only_in_icloud, sizes

MB = 1024  # in KB
INSTALLERS = (".dmg", ".pkg", ".iso", ".ipsw", ".xip", ".zip")

# Inside ~/Library/Caches, but not caches in the usual sense:
NOT_JUST_CACHE = {
    "JetBrains",   # holds Local History, the IDE's own undo for your files
    "Google",      # the same for Android Studio
    "pypoetry",    # holds whole Python environments
    "Homebrew", "Yarn", "pnpm",  # have their own clean-up command
}

# label, path under the home folder, SAFE or REVIEW, note.
# SAFE: apps rebuild it on their own. REVIEW: worth a look first.
FOLDERS = [
    ("App caches", "Library/Caches", "SAFE", "Apps rebuild these. Quit your apps first."),
    ("Chrome cache", "Library/Caches/Google/Chrome", "SAFE", "Chrome rebuilds it. Bookmarks and passwords are elsewhere."),
    ("App logs", "Library/Logs", "SAFE", "Old log files."),
    ("Saved windows", "Library/Saved Application State", "SAFE", "Which windows to reopen after a restart."),
    ("Mail attachments you opened", "Library/Containers/com.apple.mail/Data/Library/Mail Downloads", "REVIEW",
     "Copies. The originals stay in Mail, but edits you made to a copy don't."),
    ("iPhone and iPad backups", "Library/Application Support/MobileSync/Backup", "REVIEW", "May be the only backup of a device."),
    ("iPhone update files", "Library/iTunes/iPhone Software Updates", "SAFE", "Downloaded again when needed."),
    ("Xcode build files", "Library/Developer/Xcode/DerivedData", "SAFE", "Xcode rebuilds them."),
    ("Xcode archives", "Library/Developer/Xcode/Archives", "REVIEW", "Builds you may have shipped, with their crash symbols."),
    ("Xcode device support", "Library/Developer/Xcode/iOS DeviceSupport", "SAFE", "Comes back when you connect a device."),
    ("Simulator caches", "Library/Developer/CoreSimulator/Caches", "SAFE", "The Simulator rebuilds them."),
    ("Gradle caches", ".gradle/caches", "SAFE", "Downloaded again on the next build."),
    ("Gradle versions", ".gradle/wrapper/dists", "SAFE", "Downloaded again by projects that need them."),
    ("Maven libraries", ".m2/repository", "REVIEW", "Downloaded again, except libraries you installed by hand."),
    ("Tool caches", ".cache", "REVIEW", "May hold large downloads, such as AI models."),
    ("JetBrains caches", "Library/Caches/JetBrains", "REVIEW", "Indexes, but also Local History, the IDE's undo for your files."),
    ("VS Code cache", "Library/Application Support/Code/Cache", "SAFE", "Rebuilt on the next start."),
    ("VS Code old version data", "Library/Application Support/Code/CachedData", "SAFE", "Rebuilt on the next start."),
    ("VS Code workspace state", "Library/Application Support/Code/User/workspaceStorage", "REVIEW",
     "Open tabs and extension data per project, chat history included."),
    ("Cursor cache", "Library/Application Support/Cursor/Cache", "SAFE", "Rebuilt on the next start."),
    ("Slack cache", "Library/Application Support/Slack/Cache", "SAFE", "Rebuilt on the next start."),
]

# label, path, SAFE or REVIEW, note, the tool's own clean-up command, and a read-only command for the preview.
TOOLS = [
    ("Homebrew downloads", "Library/Caches/Homebrew", "SAFE", "Old downloads and versions.",
     "brew cleanup --prune=all", ["brew", "cleanup", "--prune=all", "--dry-run"]),
    ("npm cache", ".npm/_cacache", "SAFE", "Downloaded again when needed.", "npm cache clean --force", None),
    ("Yarn cache", "Library/Caches/Yarn", "SAFE", "Downloaded again when needed.", "yarn cache clean", None),
    ("pnpm store", "Library/pnpm/store", "SAFE", "Removes only packages no project uses.", "pnpm store prune", None),
    ("NuGet packages", ".nuget/packages", "SAFE", "Downloaded again when needed.",
     "dotnet nuget locals all --clear", ["dotnet", "nuget", "locals", "all", "--list"]),
    ("iOS simulators", "Library/Developer/CoreSimulator/Devices", "REVIEW", "Removes simulators your Xcode can't run any more.",
     "xcrun simctl delete unavailable", ["xcrun", "simctl", "list", "devices", "unavailable"]),
    ("Minikube", ".minikube", "REVIEW", "Deletes every local cluster and its data.",
     "minikube delete --all", ["minikube", "profile", "list"]),
    ("Ollama models", ".ollama/models", "REVIEW", "Pick the models you no longer use.",
     "ollama rm <model>", ["ollama", "list"]),
]


def keep_in(path):
    return NOT_JUST_CACHE if path == os.path.join(cfg.lib, "Caches") else set()


def folder_rows():
    rows = []
    there = [f for f in FOLDERS if os.path.isdir(cfg.path(f[1])) and not os.path.islink(cfg.path(f[1]))]
    for label, rel, safety, note in there:
        path = cfg.path(rel)
        o = trash.get(trash.offer(path, mode="contents", keep=keep_in(path)))
        kb = sum(sizes(o.targets()))  # only what would really move, not what stays
        if kb > 5 * MB:
            rows.append({"label": label, "path": path, "kb": kb, "safety": safety, "note": note, "id": o.id, "preview": o.id})
    return rows


def tool_rows():
    there = [t for t in TOOLS if os.path.isdir(cfg.path(t[1]))]
    return [{"label": t[0], "path": cfg.path(t[1]), "kb": kb, "safety": t[2], "note": t[3], "cmd": t[4], "preview": "tool-" + t[0]}
            for t, kb in zip(there, sizes([cfg.path(t[1]) for t in there])) if kb > 5 * MB]


def trash_row():
    path = cfg.path(".Trash")
    kb = sum(sizes(children(path)))
    return [{"label": "Your Trash", "path": path, "kb": kb, "safety": "REVIEW", "finder": True,
             "note": "Still takes space. Look through it, then choose Empty Trash in Finder."}] if kb > 5 * MB else []


def node_rows(found):
    folders = [(p, os.path.join(p.path, "node_modules")) for p in found
               if "node_modules" in p.folders and "package.json" in p.files]
    idle = projects.days_idle([p for p, _ in folders])
    rows = []
    for (p, path), kb in zip(folders, sizes([f for _, f in folders])):
        if kb < 20 * MB or os.path.islink(path):
            continue
        locked = projects.LOCKFILES & (p.files | set(os.listdir(p.root)))
        safety, note = "SAFE", f"Not edited for {idle[p.root]} days. “npm install” brings it back."
        if idle[p.root] < 30:
            safety, note = "REVIEW", f"You worked on this project {android.ago(idle[p.root])}."
        elif not locked:
            safety, note = "REVIEW", "No lock file, so a new install may bring newer versions."
        rows.append(dict(row_for(f"Libraries of {p.name}", path, kb, safety, note), group=None))
    return rows


def row_for(label, path, kb, safety, note, **offer_options):
    oid = trash.offer(path, **offer_options)
    return {"label": label, "path": path, "kb": kb, "safety": safety, "note": note, "id": oid, "preview": oid}


def installer_rows():
    rows = []
    for path in children(cfg.path("Downloads")):
        try:
            st = os.lstat(path)
        except OSError:
            continue
        if path.lower().endswith(INSTALLERS) and os.path.isfile(path) and not os.path.islink(path) and not only_in_icloud(st):
            rows.append(row_for("Installer or archive", path, file_kb(st), "REVIEW", "In your Downloads folder."))
    return rows


def android_rows(found):
    rep = android.report(found)
    return [dict(row_for(r["name"], r["path"], r["kb"], r["safety"], sentence(r["why"]), also=r.get("also", ()),
                         recheck=r["recheck"], about=lambda: android.table(rep)), group="android")
            for r in android.suggestions(rep)]


def sentence(text):
    """Starts with a capital, unless it opens with a name such as recipe-box or iPhone."""
    first = text.split(" ")[0]
    return (text[:1].upper() + text[1:] if first in {"not", "no", "only", "nothing"} else text) + "."


def rows():
    found = projects.scan()
    every = folder_rows() + tool_rows() + trash_row() + node_rows(found) + installer_rows()
    every.sort(key=lambda r: -r["kb"])
    groups = [sorted(android_rows(found), key=lambda r: -r["kb"]), docker.rows()]  # these stay together
    for group in sorted(groups, key=lambda g: sum(r["kb"] for r in g)):
        total = sum(r["kb"] for r in group)
        at = next((i for i, r in enumerate(every) if r["kb"] < total), len(every))
        while 0 < at < len(every) and every[at].get("group") and every[at].get("group") == every[at - 1].get("group"):
            at += 1  # don't split another group
        every[at:at] = group
    return every
