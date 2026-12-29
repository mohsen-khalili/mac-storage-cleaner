"""Works out which Android SDK versions and emulators nobody uses any more, and why."""
import glob
import os
import re

from . import projects as code
from .config import cfg
from .measure import children, days_since, mtime, size_kb, version_key

UNOPENED_DAYS = 90     # nobody opened the version's files for this long
PROJECT_DAYS = 180     # a project counts as active if someone edited it within this time
EMULATOR_DAYS = 60     # an emulator counts as active if it was started within this time

KINDS = {"platforms": "Platform", "system-images": "System image", "build-tools": "Build tools", "ndk": "NDK",
         "cmake": "CMake", "sources": "Sources"}


def sdk_folder():
    for path in (os.environ.get("ANDROID_HOME", ""), os.path.join(cfg.lib, "Android", "sdk")):
        if path and os.path.isdir(path) and path.startswith(cfg.home + os.sep):
            return path
    return None


def installed(sdk):
    """[(kind, version, path)]. A system image's version is 'android-34/google_apis/arm64-v8a'."""
    found = []
    for kind in KINDS:
        depth = "*/*/*" if kind == "system-images" else "*"
        base = os.path.join(sdk, kind)
        found += [(kind, os.path.relpath(p, base), p) for p in sorted(glob.glob(os.path.join(base, depth)))
                  if os.path.isdir(p) and not os.path.islink(p)]
    return found


def last_touched(folder):
    """The newest date on the first few hundred files: opened, changed or installed."""
    newest, seen = 0, 0
    for here, _, files in os.walk(folder):
        for f in files:
            try:
                st = os.lstat(os.path.join(here, f))
            except OSError:
                continue
            newest = max(newest, st.st_atime, st.st_mtime, 0 if cfg.demo else st.st_ctime)
            seen += 1
        if seen > 300:
            break
    return newest


# ---------------------------------------------------------------- who needs what
def needs_of(root):
    """The SDK versions a Gradle project asks for in its build files, as {(kind, version)}."""
    text = ""
    for here, folders, files in os.walk(root):
        folders[:] = [d for d in folders if d not in code.SKIP and not d.startswith(".")]
        if here.count(os.sep) - root.count(os.sep) >= 4:
            folders[:] = []
        for f in files:
            if f.endswith((".gradle", ".gradle.kts", ".versions.toml")) or f == "gradle.properties" \
                    or (f.endswith((".kt", ".kts")) and ("buildSrc" in here or "build-logic" in here)):
                try:
                    with open(os.path.join(here, f), errors="replace") as fh:
                        text += fh.read(200000) + "\n"
                except OSError:
                    pass
    text = re.sub(r"(?m)//.*$", "", text)
    needs = set()
    for api in re.findall(r"compile[-_]?sdk(?:[-_]?version)?\s*(?:=|\(|\s)\s*[\"']?(?:android-)?(\d+)", text, re.I):
        needs |= {("platforms", f"android-{api}"), ("sources", f"android-{api}")}
    needs |= {("build-tools", v) for v in re.findall(r"build[-_]?tools(?:[-_]?version)?\s*(?:=|\(|\s)\s*[\"']([\d.]+)", text, re.I)}
    needs |= {("ndk", v) for v in re.findall(r"ndk[-_]?version\s*(?:=|\(|\s)\s*[\"']([\d.]+)", text, re.I)}
    needs |= {("cmake", v) for v in re.findall(r"cmake\s*\{[^}]*?version\s*(?:=|\s)\s*[\"']([\d.]+)", text, re.I)}
    return needs


def android_projects(found=None):
    """[{name, path, days, needs}] for every Gradle project that builds for Android."""
    roots = {p.root for p in (code.scan() if found is None else found)
             if p.files & {"settings.gradle", "settings.gradle.kts", "build.gradle", "build.gradle.kts"}}
    out = []
    for root in sorted(roots):
        needs = needs_of(root)
        manifests = ("app/src/main/AndroidManifest.xml", "android/app/src/main/AndroidManifest.xml")
        if needs or any(os.path.exists(os.path.join(root, *m.split("/"))) for m in manifests):
            out.append({"name": os.path.basename(root), "path": root, "days": code.idle(root), "needs": needs})
    return out


def emulators():
    """[{name, folder, ini, image, days}]"""
    out = []
    for ini in glob.glob(cfg.path(".android", "avd", "*.ini")):
        folder = ini[:-4] + ".avd"
        if not os.path.isdir(folder):
            continue
        image = re.search(r"(?m)^image\.sysdir\.1\s*=\s*system-images/(.+?)/?\s*$", read(os.path.join(folder, "config.ini")))
        out.append({"name": os.path.basename(ini)[:-4].replace("_", " "), "folder": folder, "ini": ini,
                    "image": image.group(1).replace("\\", "/") if image else None, "days": emulator_idle(folder)})
    return out


def emulator_idle(folder):
    return days_since(max([mtime(p) for p in children(folder)] or [mtime(folder)]))


def read(path):
    try:
        with open(path, errors="replace") as f:
            return f.read()
    except OSError:
        return ""


# ---------------------------------------------------------------- the verdict
def newest_versions(pieces):
    """The newest version of each kind. Preview versions with no number count as newest."""
    top = {}
    for kind, version, _ in pieces:
        head = version.split("/")[0]
        key = version_key(head) if re.search(r"\d", head) else (float("inf"),)
        top[kind] = max(top.get(kind, (0,)), key)
    return top


def report(found=None):
    """Every SDK piece and emulator with keep/suggest, a safety label and the reason in plain words."""
    sdk = sdk_folder()
    pieces = installed(sdk) if sdk else []
    apps, avds = android_projects(found), emulators()
    top = newest_versions(pieces)
    unclear = [a["name"] for a in apps if a["days"] < PROJECT_DAYS and not any(k == "platforms" for k, _ in a["needs"])]
    rows = []
    for kind, version, path in pieces:
        users = [a for a in apps if (kind, version) in a["needs"]]
        starters = [e for e in avds if kind == "system-images" and e["image"] == version]
        active = [a for a in users if a["days"] < PROJECT_DAYS]
        running = [e for e in starters if e["days"] < EMULATOR_DAYS]
        idle = days_since(last_touched(path))
        head = version.split("/")[0]
        row = {"kind": kind, "name": f"{KINDS[kind]} {version}", "path": path, "suggest": False, "safety": "SAFE"}
        if (version_key(head) if re.search(r"\d", head) else (float("inf"),)) == top[kind]:
            row["why"] = "newest version, Android Studio uses it by default"
        elif active:
            row["why"] = f"{active[0]['name']} needs it, edited {ago(active[0]['days'])}"
        elif running:
            row["why"] = f"emulator {running[0]['name']} uses it, started {ago(running[0]['days'])}"
        elif idle < UNOPENED_DAYS:
            row["why"] = f"opened or installed {ago(idle)}"
        else:
            row["suggest"] = True
            if users:
                row.update(safety="REVIEW", why=f"only {users[0]['name']} needs it, untouched for {users[0]['days']} days")
            elif starters:
                row.update(safety="REVIEW", why=f"only emulator {starters[0]['name']} uses it, not started for {starters[0]['days']} days")
            elif kind in ("platforms", "sources") and unclear:
                row.update(safety="REVIEW", why=f"not opened for {idle} days, but I couldn't read which version {unclear[0]} needs")
            else:
                row["why"] = f"no project or emulator uses it, not opened for {idle} days"
        rows.append(row)
    for e in avds:
        row = {"kind": "emulator", "name": f"Emulator {e['name']}", "path": e["folder"], "also": [e["ini"]],
               "suggest": e["days"] >= EMULATOR_DAYS, "safety": "REVIEW",
               "why": f"not started for {e['days']} days. Apps and data inside it go too" if e["days"] >= EMULATOR_DAYS
               else f"started {ago(e['days'])}"}
        rows.append(row)
    return {"rows": rows, "projects": apps}


def ago(days):
    return "today" if days == 0 else "yesterday" if days == 1 else f"{days} days ago"


def suggestions(rep):
    out = []
    for r in rep["rows"]:
        if r["suggest"]:
            kb = size_kb(r["path"])
            if kb:
                out.append(dict(r, kb=kb, recheck=still_unused(r)))
    return out


def still_unused(row):
    def check():
        if row["kind"] == "emulator":
            return "This emulator was started after the scan." if emulator_idle(row["path"]) < EMULATOR_DAYS else None
        return "Something opened this version after the scan." if days_since(last_touched(row["path"])) < UNOPENED_DAYS else None
    return check


def table(rep):
    """The whole SDK for the preview, kept and suggested alike."""
    needs = [[a["name"], ago(a["days"]), ", ".join(sorted(f"{KINDS[k]} {v}" for k, v in a["needs"] if k != "sources"))
              or "no version found in its build files", None] for a in rep["projects"]]
    return [{"title": "Your whole Android SDK", "rows": [[r["name"], "", ("suggested: " if r["suggest"] else "stays: ") + r["why"],
                                                         r["suggest"]] for r in rep["rows"]]},
            {"title": "Android projects found, and what each one needs", "rows": needs}]
