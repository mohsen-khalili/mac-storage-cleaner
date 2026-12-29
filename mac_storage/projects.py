"""Finds code projects, when each was last worked on, and which of their folders can be rebuilt."""
import os

from . import shell
from .config import cfg
from .measure import POOL, days_since, mtime

ROOTS = ["Projects", "projects", "Developer", "Code", "code", "dev", "src", "repos", "work", "workspace", "github",
         "GitHub", "IdeaProjects", "AndroidStudioProjects", "StudioProjects", "WebstormProjects", "PycharmProjects",
         "RiderProjects", "Documents", "Desktop"]
MARKERS = {"package.json", "build.gradle", "build.gradle.kts", "settings.gradle", "settings.gradle.kts", "pom.xml",
           "Cargo.toml", "Podfile", "pubspec.yaml", "go.mod", "pyproject.toml", "requirements.txt", "setup.py",
           "composer.json", "Package.swift"}
LOCKFILES = {"package-lock.json", "yarn.lock", "pnpm-lock.yaml", "bun.lockb", "bun.lock", "npm-shrinkwrap.json"}

# Folder names that only a tool creates, with the file that proves which tool, if one is needed.
MADE_BY_TOOLS = {
    "node_modules": ("downloaded libraries", "package.json"), "Pods": ("downloaded libraries", "Podfile"),
    ".dart_tool": ("build cache", "pubspec.yaml"), ".gradle": ("build cache", None), ".next": ("build output", None),
    ".nuxt": ("build output", None), ".angular": ("build cache", None), ".turbo": ("build cache", None),
    ".parcel-cache": ("build cache", None), "DerivedData": ("build output", None),
}
# People also use these names for their own files, so git must confirm that the folder is ignored and untracked.
ASK_GIT = {"build": "build output", "target": "build output", "dist": "build output", "bin": "build output",
           "obj": "build output", "vendor": "downloaded libraries"}
VENVS = {"venv", ".venv"}
SKIP = set(MADE_BY_TOOLS) | set(ASK_GIT) | VENVS | {"Library", "site-packages"}

MAX_DEPTH = 6
MAX_FILES = 60000


class Project:
    def __init__(self, path, root, files, folders):
        self.path, self.root = path, root
        self.files, self.folders = set(files), set(folders)
        self.name = os.path.basename(path)


def roots():
    """The usual code folders that exist, each once even where 'Code' and 'code' are the same folder."""
    found, seen = [], set()
    for name in ROOTS:
        try:
            st = os.stat(cfg.path(name))
        except OSError:
            continue
        if (st.st_dev, st.st_ino) not in seen:
            seen.add((st.st_dev, st.st_ino))
            found.append(cfg.path(name))
    return found


def within(path, folder):
    return path == folder or path.startswith(folder + os.sep)


def is_bundle(name):
    return os.path.splitext(name)[1].lower() in {".app", ".bundle", ".framework", ".photoslibrary", ".pvm", ".utm"}


def scan():
    """Every folder that looks like a project. `root` is the git repository or the outermost project around it."""
    found = []
    for base in roots():
        repos, outer = [], []
        for here, folders, files in os.walk(base):
            if ".git" in folders or ".git" in files:
                repos.append(here)
            if MARKERS & set(files) or any(f.endswith((".csproj", ".sln")) for f in files) \
                    or any(d.endswith(".xcodeproj") for d in folders):
                outer.append(here)
                around = [r for r in repos if within(here, r)]
                root = max(around, key=len) if around else min((o for o in outer if within(here, o)), key=len)
                found.append(Project(here, root, files, folders))
            deep = here.count(os.sep) - base.count(os.sep) >= MAX_DEPTH
            folders[:] = [] if deep else sorted(d for d in folders
                                                if d not in SKIP and not d.startswith(".") and not is_bundle(d))
    return found


def last_worked_on(root):
    """The newest change to the project's own files or its git history. Unknown counts as just now."""
    newest = max(mtime(os.path.join(root, ".git", n)) for n in ("HEAD", "index", "FETCH_HEAD", "logs/HEAD"))
    seen = 0
    for here, folders, files in os.walk(root):
        folders[:] = [d for d in folders if d not in SKIP and not d.startswith(".")]
        for f in files:
            if f != ".DS_Store":
                newest = max(newest, mtime(os.path.join(here, f)))
        seen += len(files)
        if seen > MAX_FILES:
            return float("inf")
    return newest or mtime(root)


def days_idle(projects):
    """{root: days since anyone worked on it}"""
    every = sorted({p.root for p in projects})
    return dict(zip(every, POOL.map(lambda r: idle(r), every)))


def idle(root):
    worked = last_worked_on(root)
    return 0 if worked == float("inf") else days_since(worked)


def rebuildable(project):
    """Folders in this project that a tool can make again, as (path, what it is)."""
    out = []
    for name in sorted(project.folders):
        path = os.path.join(project.path, name)
        if os.path.islink(path):
            continue
        if name in MADE_BY_TOOLS:
            kind, proof = MADE_BY_TOOLS[name]
            if proof is None or proof in project.files:
                out.append((path, kind))
        elif name in VENVS:
            if os.path.exists(os.path.join(path, "pyvenv.cfg")) and project.files & {"requirements.txt", "pyproject.toml", "setup.py"}:
                out.append((path, "Python packages"))
        elif name in ASK_GIT and git_ignores(project.path, name):
            out.append((path, ASK_GIT[name]))
    return out


def git_ignores(folder, name):
    """True only if git ignores the folder and tracks nothing inside it."""
    git = ["git", "-c", "core.fsmonitor=false", "-c", "core.hooksPath=/dev/null", "-C", folder]
    if not shell.run(git + ["check-ignore", "-q", name]).ok:
        return False
    tracked = shell.run(git + ["ls-files", "--", name])
    return tracked.ok and not tracked.out
