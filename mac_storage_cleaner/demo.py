"""A made-up Mac for --demo, the tests and the screenshots. Nothing here comes from a real person's disk.

It builds a small home folder in a temporary place, where 1 MB on disk is shown as 1 GB, and it answers
for the programs the app would normally ask, such as Docker. The demo has its own Trash.
"""
import atexit
import hashlib
import json
import os
import plistlib
import shutil
import sqlite3
import tempfile
import time

from . import shell
from .config import cfg

DAY = 86400
GB = 1024 * 1024  # bytes on disk for one GB on screen
MB = GB // 1024
LAST_OPENED = {"Parcel Studio": 3, "Fernway": 1, "Android Studio": 1, "Docker": 2, "Visual Studio Code": 0, "Tidepool Audio": 640,
               "Lantern CAD": 803, "Slack": 0}


class Home:
    """Writes files and remembers which dates to give them once everything is in place."""

    def __init__(self, base):
        self.base, self.ages = base, {}

    def file(self, rel, size, days=1, same_as=None):
        path = os.path.join(self.base, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        block = hashlib.sha256((same_as or rel).encode()).digest() * 128
        with open(path, "wb") as f:
            left = int(size)
            while left > 0:
                f.write(block[:left])
                left -= len(block)
        self.ages[path] = days
        return path

    def text(self, rel, text, days=1):
        path = os.path.join(self.base, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as f:
            f.write(text)
        self.ages[path] = days

    def app(self, name, bundle_id, size):
        self.file(f"Applications/{name}.app/Contents/MacOS/{name}", size, 40)
        path = os.path.join(self.base, f"Applications/{name}.app/Contents/Info.plist")
        with open(path, "wb") as f:
            plistlib.dump({"CFBundleIdentifier": bundle_id}, f)

    def settle_dates(self):
        """A folder is as old as the newest thing in it."""
        now = time.time()
        for here, folders, files in os.walk(self.base, topdown=False):
            newest = None
            for name in folders + files:
                path = os.path.join(here, name)
                days = self.ages.get(path, 1)
                if not os.path.isdir(path):
                    os.utime(path, (now - days * DAY - 60,) * 2)
                newest = days if newest is None else min(newest, days)
            self.ages[here] = newest if newest is not None else 1
            os.utime(here, (now - self.ages[here] * DAY - 60,) * 2)


# original name, GB, days old, kind (1 is video), subtype, deleted, hidden, how it came in, more files that belong to it
PHOTOS = [
    ("IMG_2041.MOV", 6.2, 420, 1, 0, 0, 0, 6, ()), ("IMG_3377.MOV", 3.1, 150, 1, 101, 0, 0, 6, ()),
    ("IMG_1180.MOV", 2.4, 45, 1, 0, 1, 0, 6, ()), ("IMG_4102.HEIC", 0.4, 12, 0, 0, 1, 0, 6, ()),
    ("RPReplay_Final.MP4", 1.6, 210, 1, 103, 0, 0, 6, ()), ("IMG_3920.PNG", 0.02, 95, 0, 10, 0, 0, 6, ()),
    ("IMG_4150.PNG", 0.02, 3, 0, 10, 0, 0, 6, ()), ("IMG_3001.HEIC", 0.5, 200, 0, 2, 0, 0, 6, ("_3.mov",)),
    ("IMG_2222.MOV", 0.9, 300, 1, 0, 0, 1, 6, ()), ("IMG_0007.HEIC", 0, 900, 0, 0, 0, 0, 6, ()),
    ("Shared picnic.JPG", 0, 60, 0, 0, 0, 0, 4, ()), ("IMG_0815.MOV", 0, 700, 1, 0, 0, 0, 6, ()),
    ("From a message.JPG", 0, 30, 0, 0, 0, 0, 12, ()),
]
IN_ICLOUD = {"IMG_0007.HEIC": 0.02, "Shared picnic.JPG": 0.01, "IMG_0815.MOV": 4.8}  # GB, for the ones with a size of 0 above


def photo_library(h):
    """The parts of a Photos library that the app reads. A size of 0 means that only iCloud has the original."""
    lib = "Pictures/Photos Library.photoslibrary"
    h.file(f"{lib}/resources/derivatives/0/preview.jpeg", 2.6 * GB)
    h.file(f"{lib}/resources/renders/0/edit.jpeg", 1.1 * GB)
    path = os.path.join(h.base, lib, "database", "Photos.sqlite")
    os.makedirs(os.path.dirname(path))
    db = sqlite3.connect(path)
    db.execute("CREATE TABLE ZASSET (Z_PK INTEGER PRIMARY KEY, ZFILENAME, ZDATECREATED, ZKIND, ZKINDSUBTYPE, ZTRASHEDSTATE, ZHIDDEN, ZSAVEDASSETTYPE)")
    db.execute("CREATE TABLE ZADDITIONALASSETATTRIBUTES (ZASSET, ZORIGINALFILENAME, ZORIGINALFILESIZE)")
    for n, (name, gb, days, kind, subtype, deleted, hidden, saved, more) in enumerate(PHOTOS, 1):
        uuid, ext = f"{n:X}0000000-DE30-4000-8000-00000000000{n:X}", os.path.splitext(name)[1].lower()
        for end in (ext,) + more if gb else ():
            h.file(f"{lib}/originals/{uuid[0]}/{uuid}{end}", gb * GB)
        db.execute("INSERT INTO ZASSET VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                   (n, uuid + ext, time.time() - days * DAY - 978307200, kind, subtype, deleted, hidden, saved))
        db.execute("INSERT INTO ZADDITIONALASSETATTRIBUTES VALUES (?, ?, ?)", (n, name, int((gb or IN_ICLOUD.get(name, 0)) * GB) or None))
    db.commit()
    db.close()


def build(base):
    h = Home(base)
    # Apps
    h.app("Parcel Studio", "com.parcelstudio.mac", 2.1 * GB)
    h.app("Fernway", "org.fernway.browser", 0.6 * GB)
    h.app("Android Studio", "com.google.android.studio", 3.2 * GB)
    h.app("Docker", "com.docker.docker", 2.0 * GB)
    h.app("Visual Studio Code", "com.microsoft.VSCode", 0.7 * GB)
    h.app("Tidepool Audio", "audio.tidepool.app", 4.4 * GB)
    h.app("Lantern CAD", "com.lanterncad.desktop", 6.8 * GB)
    h.app("Slack", "com.tinyspeck.slackmacgap", 0.5 * GB)

    # Code: one project in use, two forgotten
    web = "Projects/plant-journal"
    h.text(f"{web}/package.json", "{}", 2)
    h.text(f"{web}/package-lock.json", "{}", 2)
    h.file(f"{web}/src/app.js", 40, 2)
    h.file(f"{web}/node_modules/bundle.js", 0.9 * GB, 2)
    old = "Projects/recipe-box"
    h.text(f"{old}/.git/HEAD", "ref: refs/heads/main", 210)
    h.text(f"{old}/package.json", "{}", 210)
    h.text(f"{old}/package-lock.json", "{}", 210)
    h.file(f"{old}/src/index.js", 40, 210)
    h.file(f"{old}/node_modules/packages.js", 1.7 * GB, 210)
    h.file(f"{old}/.next/output.js", 0.8 * GB, 210)
    trail = "AndroidStudioProjects/TrailMap"
    h.text(f"{trail}/settings.gradle.kts", 'include(":app")', 320)
    h.text(f"{trail}/app/build.gradle.kts", 'android {\n  compileSdk = 31\n  buildToolsVersion = "31.0.0"\n}', 320)
    h.text(f"{trail}/app/src/main/AndroidManifest.xml", "<manifest/>", 320)
    h.file(f"{trail}/.gradle/cache.bin", 0.6 * GB, 320)
    h.file(f"{trail}/app/build/outputs.apk", 1.1 * GB, 320)
    tide = "AndroidStudioProjects/TideClock"
    h.text(f"{tide}/settings.gradle.kts", 'include(":app")', 4)
    h.text(f"{tide}/gradle/libs.versions.toml", '[versions]\ncompileSdk = "35"\n', 4)
    h.text(f"{tide}/app/build.gradle.kts", 'android {\n  compileSdk = libs.versions.compileSdk.get().toInt()\n  ndkVersion = "26.1.10909125"\n}', 4)
    h.text(f"{tide}/app/src/main/AndroidManifest.xml", "<manifest/>", 4)

    # More forgotten projects: a front-end one, a Python one, an iOS one and a Rust one
    shop = "Projects/shop-front"
    h.text(f"{shop}/package.json", "{}", 140)
    h.text(f"{shop}/pnpm-lock.yaml", "", 140)
    h.file(f"{shop}/src/main.ts", 40, 140)
    h.file(f"{shop}/node_modules/packages.js", 1.3 * GB, 140)
    h.file(f"{shop}/.angular/cache.bin", 0.9 * GB, 140)
    h.file(f"{shop}/dist/bundle.js", 0.2 * GB, 140)
    h.text("Projects/price-model/pyproject.toml", "", 175)
    h.text("Projects/price-model/.venv/pyvenv.cfg", "", 175)
    h.file("Projects/price-model/.venv/lib/packages.so", 1.6 * GB, 175)
    h.text("Projects/harbor-ios/Podfile", "", 260)
    h.file("Projects/harbor-ios/Pods/frameworks.a", 0.7 * GB, 260)
    h.text("Projects/log-sifter/Cargo.toml", "", 190)
    h.file("Projects/log-sifter/target/release.bin", 2.4 * GB, 190)

    # Android SDK and emulators
    sdk = "Library/Android/sdk"
    for api, days in ((30, 500), (31, 320), (33, 260), (35, 4), (36, 20)):
        h.file(f"{sdk}/platforms/android-{api}/android.jar", 0.1 * GB, days)
        h.file(f"{sdk}/sources/android-{api}/src.zip", 0.05 * GB, days)
    for tools, days in (("31.0.0", 320), ("33.0.1", 260), ("36.0.0", 4)):
        h.file(f"{sdk}/build-tools/{tools}/aapt2", 0.15 * GB, days)
    for ndk, days in (("23.1.7779620", 420), ("26.1.10909125", 4), ("27.0.12077973", 100)):
        h.file(f"{sdk}/ndk/{ndk}/toolchain.bin", 2.3 * GB, days)
    for api, days in ((31, 290), (33, 260), (35, 4)):
        h.file(f"{sdk}/system-images/android-{api}/google_apis/arm64-v8a/system.img", 3.4 * GB, days)
    for name, api, days in (("Pixel_4_Old", 31, 290), ("Pixel_9", 35, 4)):
        h.text(f".android/avd/{name}.ini", f"target=android-{api}\n", days)
        h.text(f".android/avd/{name}.avd/config.ini", f"image.sysdir.1=system-images/android-{api}/google_apis/arm64-v8a/\n", days)
        h.file(f".android/avd/{name}.avd/userdata.img", 5.2 * GB, days)

    # Downloads, copies, screenshots, big files
    h.file("Downloads/Slack-4.41.105-macOS.dmg", 0.2 * GB, 90)
    h.file("Downloads/ParcelStudio-3.2.dmg", 1.3 * GB, 60)
    h.file("Downloads/fonts-and-textures.zip", 2.6 * GB, 130)
    h.file("Movies/Lake weekend.mov", 7.4 * GB, 25, same_as="lake")
    h.file("Downloads/Lake weekend (1).mov", 7.4 * GB, 20, same_as="lake")
    h.file("Documents/Talks/Keynote draft.mp4", 1.9 * GB, 80, same_as="talk")
    h.file("Desktop/Keynote draft.mp4", 1.9 * GB, 70, same_as="talk")
    h.file("Desktop/Screen Recording 2026-03-02 at 10.12.44.mov", 3.1 * GB, 200)
    h.file("Desktop/Screenshot 2026-05-11 at 09.30.02.png", 0.01 * GB, 150)
    h.file("Movies/Garden timelapse raw.mov", 18.5 * GB, 410)
    photo_library(h)
    h.file("Pictures/Camera/DSC_0412.NEF", 0.09 * GB, 260)
    h.file("Pictures/Camera/DSC_0413.NEF", 0.08 * GB, 260)
    h.file("Pictures/Panorama of the bay.tiff", 0.31 * GB, 500)
    h.file("Desktop/Poster final.psd", 0.24 * GB, 35)
    h.file("Music/Demos/take-7.wav", 0.8 * GB, 45)

    # Library
    h.file("Library/Caches/com.tinyspeck.slackmacgap/data", 0.9 * GB)
    h.file("Library/Caches/org.fernway.browser/data", 2.2 * GB)
    h.file("Library/Caches/ms-playwright/chromium", 1.4 * GB, 100)
    h.file("Library/Caches/Homebrew/downloads.tar", 1.8 * GB, 50)
    h.file("Library/Caches/Yarn/v6/packages.tgz", 1.1 * GB, 60)
    h.file("Library/Caches/pip/http/wheels", 0.8 * GB, 40)
    h.file("Library/Caches/Cypress/app.zip", 1.2 * GB, 90)
    h.file("Library/Caches/JetBrains/WebStorm2025.1/index", 1.9 * GB, 230)
    h.file("Library/Caches/JetBrains/WebStorm2026.2/index", 0.9 * GB)
    h.file(".npm/_cacache/content", 2.3 * GB, 6)
    h.file("Library/pnpm/store/v10/files", 3.6 * GB, 9)
    h.file("Library/Caches/Google/AndroidStudio2024.1/index", 2.9 * GB, 190)
    h.file("Library/Caches/Google/AndroidStudio2026.1/index", 1.2 * GB)
    h.file("Library/Application Support/Google/AndroidStudio2024.1/options.xml", 0.4 * GB, 190)
    h.file("Library/Application Support/Google/AndroidStudio2026.1/options.xml", 0.4 * GB)
    h.file("Library/Application Support/Google/Chrome/Default/History", 1.6 * GB)
    h.file("Library/Application Support/Google/Chrome/OptGuideOnDeviceModel/weights.bin", 4.0 * GB, 12)
    h.file("Library/Application Support/MobileSync/Backup/0000-demo-phone/Manifest.db", 11.2 * GB, 500)
    h.file("Library/Application Support/Slack/Cache/data", 0.7 * GB)
    h.file("Library/Developer/Xcode/DerivedData/Harbor/build.o", 6.3 * GB, 33)
    h.file("Library/Developer/Xcode/iOS DeviceSupport/iPhone 18.2/symbols", 5.4 * GB, 300)
    h.file("Library/Developer/CoreSimulator/Devices/demo-device/data.img", 7.8 * GB, 45)
    for version, days in (("v20.11.0", 400), ("v20.19.4", 120), ("v24.4.1", 2)):
        h.file(f".nvm/versions/node/{version}/bin/node", 0.18 * GB, days)
    for build, days in (("temurin-21.0.2.jdk", 500), ("temurin-21.0.8.jdk", 60)):
        h.file(f"Library/Java/JavaVirtualMachines/{build}/Contents/Home/lib/modules", 0.3 * GB, days)
    h.file("Library/Logs/diagnostics.log", 0.3 * GB, 8)
    h.file("Library/Containers/com.docker.docker/Data/vms/0/Docker.raw", 38 * GB)
    h.file("Library/Containers/net.mapmoth.viewer/Data/tiles.db", 2.4 * GB, 380)
    h.file(".ollama/models/blobs", 9.1 * GB, 70)
    h.file(".gradle/caches/modules.bin", 1.5 * GB, 4)
    h.file(".vscode/extensions/demo.linter-2.4.0/main.js", 0.1 * GB, 90)
    h.file(".vscode/extensions/demo.linter-2.5.1/main.js", 0.1 * GB, 5)
    for version, days in (("7.4", 320), ("8.2", 260), ("8.9", 60), ("9.1", 4)):
        h.file(f".gradle/wrapper/dists/gradle-{version}-bin/gradle.zip", 0.25 * GB, days)
    h.file(".Trash/old-export.zip", 1.2 * GB, 9)
    h.settle_dates()
    return base


# ---------------------------------------------------------------- answers for other programs
IMAGES = [("sha256:a1", "postgres", "16", "438MB"), ("sha256:b2", "node", "18", "1.09GB"), ("sha256:c3", "recipe-box", "dev", "2.31GB")]
CONTAINERS = [("f1", "plant-db", "postgres:16", "running", "Up 2 days", "63B (virtual 438MB)"),
              ("f2", "old-api", "node:18", "exited", "Exited (0) 5 months ago", "214MB (virtual 1.3GB)")]
VOLUMES = [("plant-db-data", "812MB", False), ("recipe-db-data", "3.42GB", True)]


def lines(rows):
    return "\n".join(json.dumps(r) for r in rows)


def answer(args):
    line = " ".join(args)
    if args[0] == "mdls":
        days = LAST_OPENED.get(os.path.basename(args[-1])[:-4])
        return shell.Result(True, "(null)" if days is None else time.strftime("%Y-%m-%d 09:00:00 +0000", time.gmtime(time.time() - days * DAY)))
    if args[0] == "mdfind":
        return shell.Result(True, "")
    if args[0] == "git":
        return shell.Result("ls-files" in args or args[-1] in ("build", "dist", "target"), "")
    if args[0] == "docker":
        return shell.Result(True, docker_answer(line))
    if args[0] == "brew":
        return shell.Result(True, "Would remove: ~/Library/Caches/Homebrew/downloads.tar (1.8GB)")
    if args[0] == "ollama":
        return shell.Result(True, "NAME               SIZE      MODIFIED\nexample-model:8b   9.1 GB    2 months ago")
    return shell.Result(False, f"“{args[0]}” is not part of the demo.")


def docker_answer(line):
    if line.startswith("docker info"):
        return "28.0.0"
    if line.startswith("docker system df -v"):
        return lines([{"Volumes": [{"Name": n, "Size": s} for n, s, _ in VOLUMES]}])
    if line.startswith("docker system df"):
        return lines([{"Type": "Images", "Reclaimable": "2.31GB (60%)"}, {"Type": "Containers", "Reclaimable": "214MB (99%)"},
                      {"Type": "Local Volumes", "Reclaimable": "3.42GB (80%)"}, {"Type": "Build Cache", "Reclaimable": "12.6GB"}])
    if line.startswith("docker ps -aq"):
        return "f1\nf2"
    if line.startswith("docker inspect"):
        return "sha256:a1\nsha256:b2"
    if line.startswith("docker ps -a"):
        return lines([{"ID": i, "Names": n, "Image": m, "State": s, "Status": t, "Size": z} for i, n, m, s, t, z in CONTAINERS])
    if line.startswith("docker image ls"):
        return lines([{"ID": i, "Repository": r, "Tag": t, "Size": s} for i, r, t, s in IMAGES])
    if line.startswith("docker volume ls -q"):
        return "\n".join(n for n, _, unused in VOLUMES if unused)
    if line.startswith("docker volume ls"):
        return lines([{"Name": n} for n, _, _ in VOLUMES])
    return ""


def use():
    """Points the whole app at a new made-up home, which goes away when the app quits."""
    place = tempfile.mkdtemp(prefix="mac-storage-cleaner-demo-")
    atexit.register(shutil.rmtree, place, True)
    base = os.path.join(os.path.realpath(place), "Users", "sam")
    os.makedirs(base)
    build(base)
    cfg.use_home(base)
    cfg.app_roots = [cfg.path("Applications")]
    cfg.scale, cfg.demo = 1024, True
    os.environ.pop("ANDROID_HOME", None)
    shell.fake = answer
    return base
