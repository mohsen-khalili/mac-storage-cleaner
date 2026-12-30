"""python3 -m unittest. Every test works on the made-up home from demo.py or in a temporary folder."""
import http.client
import json
import os
import pathlib
import sqlite3
import stat
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

from mac_storage_cleaner import android, demo, docker, folders, junk, measure, media, photokit, photos, preview, projects, shell, smart, trash
from mac_storage_cleaner.config import cfg
from mac_storage_cleaner.server import Server

DAY = 86400


class OnDemoHome(unittest.TestCase):
    def setUp(self):
        trash.reset()
        measure.forget_sizes()
        demo.use()

    def exists(self, rel):
        return os.path.lexists(cfg.path(rel))

    def scan(self):
        smart._state.update(steps=[{"name": n, "status": "wait"} for n, _ in smart.CHECKS], findings=[])
        smart.run()
        self.assertEqual([s for s in smart.status()["steps"] if s["status"] != "ok"], [])
        return {f["id"]: f for f in smart.status()["findings"]}

    def paths(self, finding):
        return {cfg.short(i["path"])[2:] for i in finding["items"]}


class WhatMayMove(OnDemoHome):
    def refused(self, rel_or_path):
        path = rel_or_path if rel_or_path.startswith("/") else cfg.path(rel_or_path)
        os.makedirs(os.path.dirname(path), exist_ok=True) if path.startswith(cfg.home) else None
        if not os.path.lexists(path) and path.startswith(cfg.home):
            os.makedirs(path)
        self.assertIsNotNone(trash.why_not(path), path)

    def test_folders_that_always_stay(self):
        for rel in ("Documents", "Downloads", "Library", "Library/Caches", "Library/Application Support", "Library/Keychains",
                    "Library/Keychains/login.keychain-db", ".ssh", ".ssh/id_ed25519", "library/keychains/x", "Projects",
                    "Library/Mail/V10", ".Trash/x", "Library/Mobile Documents"):
            self.refused(rel)
        self.refused(cfg.home)

    def test_outside_home_stays(self):
        self.refused("/etc/hosts")
        self.refused(os.path.dirname(cfg.home))

    def test_odd_paths_stay(self):
        self.refused(cfg.home + "/Downloads/../.ssh")
        self.assertIsNotNone(trash.why_not("Downloads/x"))
        self.assertIsNotNone(trash.why_not(cfg.path("Downloads/not-there")))

    def test_links_are_not_followed(self):
        outside = tempfile.mkdtemp()
        with open(os.path.join(outside, "precious.txt"), "w") as f:
            f.write("x")
        os.symlink(os.path.join(outside, "precious.txt"), cfg.path("Downloads/link.dmg"))
        os.symlink(outside, cfg.path("Downloads/linked-folder"))
        self.refused("Downloads/link.dmg")
        self.refused("Downloads/linked-folder/precious.txt")

    def test_ordinary_things_may_move(self):
        for rel in ("Downloads/ParcelStudio-3.2.dmg", "Library/Caches/ms-playwright", "Applications/Lantern CAD.app"):
            self.assertIsNone(trash.why_not(cfg.path(rel)), rel)


class Moving(OnDemoHome):
    def test_unknown_ids_do_nothing(self):
        self.assertEqual(trash.move(["nope", cfg.path("Documents")]), [])

    def test_a_changed_file_stays(self):
        path = cfg.path("Downloads/fonts-and-textures.zip")
        oid = trash.offer(path)
        with open(path, "ab") as f:
            f.write(b"new")
        self.assertFalse(trash.move([oid])[0]["ok"])
        self.assertTrue(os.path.exists(path))

    def test_plan_and_move_agree(self):
        oid = trash.offer(cfg.path("Library/Caches/ms-playwright"))
        plan = trash.plan([oid])
        self.assertTrue(self.exists("Library/Caches/ms-playwright"))
        self.assertEqual(plan["steps"][0]["count"], 1)
        self.assertTrue(trash.move([oid])[0]["ok"])
        self.assertFalse(self.exists("Library/Caches/ms-playwright"))
        self.assertTrue(self.exists(".Trash/ms-playwright"))

    def test_only_the_outer_of_two_nested_choices_moves(self):
        outer = trash.offer(cfg.path("Projects/recipe-box/node_modules"))
        inner = trash.offer(cfg.path("Projects/recipe-box/node_modules/packages.js"))
        self.assertEqual([r["id"] for r in trash.move([inner, outer])], [outer])

    def test_one_copy_always_stays(self):
        a, b = cfg.path("Documents/Talks/Keynote draft.mp4"), cfg.path("Desktop/Keynote draft.mp4")
        first, second = trash.offer(b, twin=a), trash.offer(a)
        results = trash.move([first, second])
        self.assertEqual([r["ok"] for r in results], [True, False])
        self.assertTrue(os.path.exists(a))

    def test_a_copy_stays_when_the_other_one_changed(self):
        a, b = cfg.path("Documents/Talks/Keynote draft.mp4"), cfg.path("Desktop/Keynote draft.mp4")
        oid = trash.offer(b, twin=a)
        with open(a, "r+b") as f:
            f.write(b"edited")
        self.assertFalse(trash.move([oid])[0]["ok"])
        self.assertTrue(os.path.exists(b))

    def test_two_reasons_for_one_path_keep_their_own_checks(self):
        path = cfg.path("Desktop/Keynote draft.mp4")
        self.assertNotEqual(trash.offer(path), trash.offer(path, twin=cfg.path("Documents/Talks/Keynote draft.mp4")))

    def test_caches_that_hold_more_than_cache_stay(self):
        os.makedirs(cfg.path("Library/Caches/com.apple.something"))
        os.makedirs(cfg.path("Library/Caches/JetBrains/WebStorm2026.1/LocalHistory"))
        oid = next(r["id"] for r in junk.rows() if r["label"] == "App caches")
        trash.move([oid])
        self.assertEqual(sorted(os.listdir(cfg.path("Library/Caches"))), ["Google", "Homebrew", "JetBrains", "Yarn", "com.apple.something"])

    def test_finder_gets_the_path_as_data(self):
        """A stand-in for osascript shows that quotes, line breaks and dashes in a name reach Finder untouched."""
        folder = tempfile.mkdtemp()
        tool = os.path.join(folder, "osascript")
        with open(tool, "w") as f:
            f.write(f"#!{sys.executable}\nimport os, sys\nos.remove(sys.argv[-1])\n")
        os.chmod(tool, os.stat(tool).st_mode | stat.S_IEXEC)
        path = cfg.path('Downloads/-e "quoted"\n\\ end tell.dmg')
        open(path, "w").close()
        with mock.patch.object(cfg, "demo", False), mock.patch.dict(os.environ, {"PATH": folder}):
            self.assertIsNone(trash.send_to_trash(path))
        self.assertFalse(os.path.lexists(path))

    def test_a_silent_failure_is_reported(self):
        with mock.patch.object(cfg, "demo", False), mock.patch("subprocess.run", return_value=mock.Mock(returncode=0, stderr="")):
            self.assertIsNotNone(trash.send_to_trash(cfg.path("Downloads/ParcelStudio-3.2.dmg")))


class SmartTab(OnDemoHome):
    def test_findings(self):
        found = self.scan()
        self.assertEqual(self.paths(found["projects"]), {
            "Projects/recipe-box/node_modules", "Projects/recipe-box/.next", "AndroidStudioProjects/TrailMap/.gradle",
            "AndroidStudioProjects/TrailMap/app/build", "Projects/shop-front/node_modules", "Projects/shop-front/.angular",
            "Projects/shop-front/dist", "Projects/price-model/.venv", "Projects/harbor-ios/Pods", "Projects/log-sifter/target"})
        self.assertEqual(self.paths(found["runtimes"]), {".nvm/versions/node/v20.11.0", "Library/Java/JavaVirtualMachines/temurin-21.0.2.jdk"})
        self.assertIn("Library/Caches/JetBrains/WebStorm2025.1", self.paths(found["ides"]))
        self.assertEqual(self.paths(found["installers"]), {"Downloads/Slack-4.41.105-macOS.dmg", "Downloads/ParcelStudio-3.2.dmg"})
        self.assertEqual(self.paths(found["copies"]), {"Downloads/Lake weekend (1).mov"})
        self.assertEqual(self.paths(found["duplicates"]), {"Desktop/Keynote draft.mp4"})
        self.assertEqual(self.paths(found["orphans"]), {"Library/Containers/net.mapmoth.viewer"})
        self.assertEqual(self.paths(found["apps"]), {"Applications/Lantern CAD.app", "Applications/Tidepool Audio.app"})

    def test_nothing_is_suggested_twice(self):
        every = [i["path"] for f in self.scan().values() for i in f["items"]]
        for a in every:
            self.assertEqual([b for b in every if a == b or a.startswith(b + "/")], [a])

    def test_the_kept_copy_is_never_suggested(self):
        for p in ("Movies/Lake weekend.mov", "Downloads/Lake weekend (1).mov"):  # both old enough to be "forgotten"
            os.utime(cfg.path(p), (0, 0))
        every = [i["path"] for f in self.scan().values() for i in f["items"]]
        self.assertNotIn(cfg.path("Movies/Lake weekend.mov"), every)

    def test_comparing_files_does_not_make_them_look_used(self):
        for name in ("one", "two"):
            with open(cfg.path("Movies", name + ".mov"), "wb") as f:
                f.write(name.encode() * (1 << 20))
            os.utime(cfg.path("Movies", name + ".mov"), (0, 0))
        self.assertLessEqual({"Movies/one.mov", "Movies/two.mov"}, self.paths(self.scan()["bigfiles"]))

    def test_a_project_touched_after_the_scan_keeps_its_folders(self):
        items = [i["id"] for i in self.scan()["projects"]["items"] if "recipe-box" in i["path"]]
        os.utime(cfg.path("Projects/recipe-box/src/index.js"))
        self.assertFalse(any(r["ok"] for r in trash.move(items)))
        self.assertTrue(self.exists("Projects/recipe-box/node_modules"))

    def test_moving_removes_the_item_from_the_results(self):
        items = {i["id"] for i in self.scan()["installers"]["items"]}
        trash.move(items)
        self.assertNotIn("installers", {f["id"] for f in smart.forget(items)["findings"]})

    def test_no_dates_from_macos_means_no_unused_apps(self):
        with mock.patch.object(demo, "LAST_OPENED", {}):
            self.assertNotIn("apps", self.scan())

    def test_a_failed_search_index_means_no_orphans(self):
        def no_index(args):
            return shell.Result(False, "") if args[0] == "mdfind" else demo.answer(args)
        with mock.patch.object(shell, "fake", no_index):
            self.assertNotIn("orphans", self.scan())

    def test_a_check_that_fails_does_not_stop_the_others(self):
        with mock.patch.object(smart, "CHECKS", [("Broken", lambda ctx: 1 / 0)] + smart.CHECKS):
            smart._state.update(steps=[{"name": n, "status": "wait"} for n, _ in smart.CHECKS], findings=[])
            smart.run()
        self.assertEqual(smart.status()["steps"][0]["status"], "failed")
        self.assertTrue(smart.status()["findings"])


class Projects(OnDemoHome):
    def test_git_decides_about_folders_people_also_use(self):
        repo = cfg.path("Projects/real-git")
        os.makedirs(repo + "/build")
        os.makedirs(repo + "/dist")
        for rel, text in (("package.json", "{}"), (".gitignore", "dist/\n"), ("build/webpack.config.js", "mine"), ("dist/out.js", "made")):
            with open(os.path.join(repo, rel), "w") as f:
                f.write(text)
        subprocess.run(["git", "init", "-q", repo], check=True)
        with mock.patch.object(shell, "fake", None):
            project = next(p for p in projects.scan() if p.path == repo)
            self.assertEqual([os.path.basename(p) for p, _ in projects.rebuildable(project)], ["dist"])

    def test_modules_belong_to_the_outermost_project(self):
        roots = {p.path: p.root for p in projects.scan()}
        for name in ("TideClock", "TrailMap"):
            self.assertEqual(roots[cfg.path("AndroidStudioProjects", name, "app")], cfg.path("AndroidStudioProjects", name))

    def test_git_activity_counts(self):
        os.utime(cfg.path("Projects/recipe-box/.git/HEAD"))
        self.assertEqual(projects.idle(cfg.path("Projects/recipe-box")), 0)

    def test_a_huge_project_counts_as_in_use(self):
        with mock.patch.object(projects, "MAX_FILES", 1):
            self.assertEqual(projects.idle(cfg.path("Projects/recipe-box")), 0)


class Android(OnDemoHome):
    def verdicts(self):
        return {r["name"]: (r["suggest"], r["safety"]) for r in android.report()["rows"]}

    def test_verdicts(self):
        v = self.verdicts()
        self.assertEqual(v["Platform android-30"], (True, "SAFE"))
        self.assertEqual(v["Platform android-31"], (True, "REVIEW"))  # only an old project
        self.assertFalse(v["Platform android-35"][0])                 # needed, through a version catalog
        self.assertFalse(v["Platform android-36"][0])                 # the newest
        self.assertEqual(v["NDK 23.1.7779620"], (True, "SAFE"))
        self.assertFalse(v["NDK 26.1.10909125"][0])
        self.assertEqual(v["System image android-31/google_apis/arm64-v8a"], (True, "REVIEW"))
        self.assertFalse(v["System image android-35/google_apis/arm64-v8a"][0])
        self.assertTrue(v["Emulator Pixel 4 Old"][0])
        self.assertFalse(v["Emulator Pixel 9"][0])

    def test_an_unreadable_project_makes_every_platform_a_review(self):
        with open(cfg.path("AndroidStudioProjects/TideClock/gradle/libs.versions.toml"), "w") as f:
            f.write("")
        self.assertEqual(self.verdicts()["Platform android-30"], (True, "REVIEW"))

    def test_an_emulator_takes_its_settings_file_along(self):
        row = next(r for r in junk.rows() if r["label"] == "Emulator Pixel 4 Old")
        trash.move([row["id"]])
        self.assertFalse(self.exists(".android/avd/Pixel_4_Old.avd") or self.exists(".android/avd/Pixel_4_Old.ini"))

    def test_ways_to_write_a_version(self):
        folder = tempfile.mkdtemp()
        for text, api in (("compileSdk 34", 34), ("compileSdkVersion 33", 33), ('compileSdkVersion("android-32")', 32),
                          ("compileSdk = 35", 35), ("compileSdkVersion = 29", 29)):
            with open(os.path.join(folder, "build.gradle"), "w") as f:
                f.write("android {\n  " + text + "\n}\n// compileSdk 1")
            self.assertEqual({v for k, v in android.needs_of(folder) if k == "platforms"}, {f"android-{api}"}, text)


class Docker(OnDemoHome):
    def test_four_steps_in_order(self):
        rows = [r for r in junk.rows() if r.get("group") == "docker"]
        self.assertEqual([r["preview"] for r in rows], ["docker-images", "docker-containers", "docker-volumes", "docker-cache"])
        self.assertFalse(any(r.get("id") for r in rows))  # Docker's own files are never moved

    def test_previews(self):
        gone = lambda key: [r[0] for r in preview.show(key)["sections"][0]["rows"] if r[3]]
        self.assertEqual(gone("docker-images"), ["recipe-box:dev"])
        self.assertEqual(len(gone("docker-containers")), 1)
        self.assertEqual(gone("docker-volumes"), ["recipe-db-data"])

    def test_sizes(self):
        self.assertEqual(docker.parse_size("1.5GB (40%)"), int(1.5e9 / 1024))
        self.assertEqual(docker.parse_size("12kB"), 11)
        self.assertEqual(docker.parse_size("N/A"), 0)


class JunkTab(OnDemoHome):
    def test_every_row_can_be_previewed(self):
        for r in junk.rows():
            if r.get("preview"):
                self.assertTrue(preview.show(r["preview"])["sections"], r["label"])

    def test_a_project_in_use_is_not_safe(self):
        rows = {r["label"]: r["safety"] for r in junk.rows()}
        self.assertEqual(rows["Libraries of plant-journal"], "REVIEW")
        self.assertEqual(rows["Libraries of recipe-box"], "SAFE")

    def test_previews_change_nothing(self):
        before = sorted(os.path.join(h, f) for h, _, fs in os.walk(cfg.home) for f in fs)
        for r in junk.rows():
            preview.show(r.get("preview") or "")
        self.assertEqual(before, sorted(os.path.join(h, f) for h, _, fs in os.walk(cfg.home) for f in fs))


class Photos(OnDemoHome):
    LIBRARY = "Pictures/Photos Library.photoslibrary"

    def look(self):
        return photos.report()["libraries"][0]

    def names(self, library):
        return {g["id"]: [i["name"] for i in g["items"]] for g in library["groups"]}

    def test_what_takes_space(self):
        lib = self.look()
        self.assertNotIn("error", lib)
        self.assertEqual(self.names(lib), {"deleted": ["IMG_1180.MOV", "IMG_4102.HEIC"], "videos": ["IMG_2041.MOV", "IMG_3377.MOV"], "pictures": ["IMG_3001.HEIC"],
                                           "recordings": ["RPReplay_Final.MP4"], "screenshots": ["IMG_3920.PNG"],
                                           "cloud": ["IMG_0815.MOV", "IMG_0007.HEIC"]})  # the picture from a shared album was never here
        self.assertEqual(lib["away"], 1)  # its size is unknown
        self.assertEqual(sum(p["kb"] for p in lib["parts"]), lib["kb"])

    def test_hidden_photos_are_never_named(self):
        with sqlite3.connect(cfg.path(self.LIBRARY, "database/Photos.sqlite")) as db:
            db.execute("UPDATE ZASSET SET ZHIDDEN = 1")
        db.close()
        lib = self.look()
        self.assertEqual(self.names(lib), {"deleted": []})
        self.assertEqual(lib["groups"][0]["count"], 2)

    def test_what_only_icloud_has_is_seen_through_the_largest_preview(self):
        uuid = "C0000000-DE30-4000-8000-00000000000C"
        folder = cfg.path(self.LIBRARY, "resources/derivatives")
        for rel, size in (("C/%s_1_105_c.jpeg", 900), ("masters/C/%s_4_5005_c.jpeg", 300), ("C/%s.THM", 5000)):
            path = os.path.join(folder, rel % uuid)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "wb") as f:
                f.write(b"x" * size)
        video, photo = next(g for g in self.look()["groups"] if g["id"] == "cloud")["items"]
        self.assertEqual(video["kb"], int(4.8 * demo.GB))
        self.assertEqual(photos.path_of(video["id"]), os.path.join(folder, f"C/{uuid}_1_105_c.jpeg"))
        self.assertIsNone(media.picture(photo["id"]))  # no preview, so the letters stay

    def test_a_live_photo_counts_with_its_video(self):
        kb = photos.sizes_on_disk(cfg.path(self.LIBRARY, "originals"))
        total, path = kb["80000000-DE30-4000-8000-000000000008"]
        self.assertGreaterEqual(total, 1024 * 1024)  # two files of 0.5 GB
        self.assertTrue(path.endswith(".heic"))

    def test_photos_is_asked_to_show_an_item_from_the_list_only(self):
        item = next(g for g in self.look()["groups"] if g["id"] == "videos")["items"][0]
        with mock.patch.object(cfg, "demo", False), mock.patch("subprocess.run", return_value=mock.Mock(returncode=0, stderr="")) as run:
            self.assertIsNone(photos.show(item["id"]))
            self.assertEqual(run.call_args[0][0][-1], "10000000-DE30-4000-8000-000000000001/L0/001")
            run.reset_mock()
            self.assertIsNotNone(photos.show("photo-unknown"))
            run.assert_not_called()

    def test_only_what_icloud_has_can_be_deleted_and_macos_has_the_last_word(self):
        ids = {g["id"]: g["items"][0]["id"] for g in self.look()["groups"]}
        with mock.patch("subprocess.run") as run:
            self.assertFalse(photos.delete(ids["cloud"])["deleted"])  # the demo has no real photos
            with mock.patch.object(cfg, "demo", False):
                for wrong in (ids["videos"], ids["deleted"], "photo-unknown", None):
                    self.assertFalse(photos.delete(wrong)["deleted"])
                run.assert_not_called()
                for code, out in ((0, "stopped\n"), (0, "missing\n"), (0, "refused\n"), (0, "failed\n"), (1, ""), (-6, "")):
                    run.return_value = mock.Mock(returncode=code, stdout=out)
                    answer = photos.delete(ids["cloud"])
                    self.assertFalse(answer["deleted"])
                    self.assertTrue(answer["message"])
                run.return_value = mock.Mock(returncode=0, stdout="deleted\n")
                self.assertTrue(photos.delete(ids["cloud"])["deleted"])
                self.assertEqual(run.call_args[0][0][1:], ["-m", "mac_storage_cleaner.photokit", "C0000000-DE30-4000-8000-00000000000C"])
                run.reset_mock()
                self.assertFalse(photos.delete(ids["cloud"])["deleted"])  # a second click does nothing
                run.assert_not_called()

    @unittest.skipUnless(sys.platform == "darwin", "needs macOS")
    def test_macos_can_call_back_into_python(self):
        mac, ran = photokit.Mac(), []
        queue = mac.send(mac.send(mac.cls("NSOperationQueue"), "alloc"), "init")
        for _ in range(20):
            mac.send(queue, "addOperationWithBlock:", mac.block(lambda: ran.append(1)), types=[photokit.P], returns=None)
        mac.send(queue, "waitUntilAllOperationsAreFinished", returns=None)
        self.assertEqual(len(ran), 20)

    def test_changes_photos_has_not_merged_yet_are_seen_and_left_alone(self):
        folder = cfg.path(self.LIBRARY, "database")
        db = sqlite3.connect(os.path.join(folder, "Photos.sqlite"))
        self.addCleanup(db.close)
        db.execute("PRAGMA journal_mode=WAL")
        db.execute("UPDATE ZASSET SET ZTRASHEDSTATE = 1")
        db.commit()

        def state():
            return {n: pathlib.Path(folder, n).read_bytes() for n in os.listdir(folder)}

        before = state()
        self.assertEqual(list(self.names(self.look())), ["deleted"])
        self.assertEqual(state(), before)

    def test_an_unknown_database_still_shows_sizes(self):
        with open(cfg.path(self.LIBRARY, "database/Photos.sqlite"), "wb") as f:
            f.write(b"not a database" * 100)
        lib = self.look()
        self.assertIn("error", lib)
        self.assertTrue(lib["parts"])

    def test_a_library_macos_keeps_closed(self):
        with mock.patch.object(photos.os, "listdir", side_effect=PermissionError):
            self.assertTrue(self.look()["locked"])

    def test_nothing_in_a_library_ever_moves(self):
        os.makedirs(cfg.path("Pictures/Old.PhotosLibrary/originals"))
        for rel in (self.LIBRARY, self.LIBRARY + "/originals", self.LIBRARY + "/resources/derivatives/0/preview.jpeg",
                    "Pictures/Old.PhotosLibrary/originals"):
            self.assertIn("Photos library", trash.why_not(cfg.path(rel)), rel)
            self.assertFalse(trash.move([trash.offer(cfg.path(rel))])[0]["ok"])
            self.assertTrue(self.exists(rel))


class Media(OnDemoHome):
    def listed(self):
        return {cfg.short(i["path"])[2:]: i for i in media.files()["items"]}

    def test_photos_and_videos_in_folders(self):
        found = self.listed()
        self.assertEqual(list(found)[0], "Movies/Garden timelapse raw.mov")  # the biggest
        self.assertEqual(found["Pictures/Camera/DSC_0412.NEF"]["kind"], "photo")
        self.assertFalse([p for p in found if ".photoslibrary" in p])

    def test_what_is_left_out(self):
        for rel in ("Projects/recipe-box/hero.png", "Library/Application Support/x/a.mov", ".hidden/a.mov", "Movies/Film.imovielibrary/a.mov"):
            os.makedirs(os.path.dirname(cfg.path(rel)), exist_ok=True)
            with open(cfg.path(rel), "wb") as f:
                f.write(b"x" * 100000)
            self.assertNotIn(rel, self.listed())

    def test_dotfiles_kept_in_git_do_not_hide_everything(self):
        os.makedirs(cfg.path(".git"))
        self.assertIn("Pictures/Camera/DSC_0412.NEF", self.listed())

    def test_a_chosen_video_goes_to_the_trash(self):
        self.assertTrue(trash.move([self.listed()["Movies/Garden timelapse raw.mov"]["id"]])[0]["ok"])
        self.assertTrue(self.exists(".Trash/Garden timelapse raw.mov"))
        self.assertNotIn("Movies/Garden timelapse raw.mov", self.listed())

    def test_pictures_come_from_quick_look_and_only_for_listed_media(self):
        asked = []

        def quick_look(args):
            asked.append(args[-1])
            with open(os.path.join(args[args.index("-o") + 1], "x.png"), "wb") as f:
                f.write(b"png")
            return shell.Result(True, "")
        item = self.listed()["Pictures/Camera/DSC_0412.NEF"]
        other = trash.offer(cfg.path("Downloads/fonts-and-textures.zip"))
        with mock.patch.object(shell, "fake", quick_look):
            self.assertEqual(media.picture(item["id"]), "data:image/png;base64,cG5n")
            self.assertIsNone(media.picture(cfg.path("Pictures/Camera/DSC_0413.NEF")))
            self.assertIsNone(media.picture(other))
        self.assertEqual(asked, [item["path"]])


class TheServer(OnDemoHome):
    def setUp(self):
        super().setUp()
        self.server = Server().in_background()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def ask(self, path, body=None, token=None, host=None):
        c = http.client.HTTPConnection(*self.server.server_address[:2])
        headers = {"Host": host or self.server.host, "X-Token": self.server.token if token is None else token}
        c.request("GET" if body is None else "POST", path, None if body is None else json.dumps(body), headers)
        r = c.getresponse()
        data = r.read().decode()
        c.close()
        return r.status, data

    def test_the_secret_is_needed_and_never_served(self):
        self.assertEqual(self.ask("/api/start")[0], 200)
        self.assertEqual(self.ask("/api/start", token="wrong")[0], 403)
        self.assertEqual(self.ask("/api/trash", {"ids": []}, token="")[0], 403)
        for page in ("/", "/app.js", "/style.css"):
            status, text = self.ask(page, token="")
            self.assertEqual(status, 200)
            self.assertNotIn(self.server.token, text)

    def test_other_host_names_get_nothing(self):
        for path in ("/", "/api/start"):
            self.assertEqual(self.ask(path, host="evil.example:80")[0], 403)

    def test_paths_are_not_accepted_for_the_trash(self):
        self.ask("/api/trash", {"ids": [cfg.path("Documents/Talks")], "path": cfg.path("Documents/Talks")})
        self.assertTrue(self.exists("Documents/Talks"))

    def test_explore_stays_at_home(self):
        self.assertIn("error", json.loads(self.ask("/api/explore?path=/etc")[1]))
        self.assertIn("error", json.loads(self.ask("/api/explore?path=" + cfg.home + "/../../..")[1]))
        self.assertTrue(json.loads(self.ask("/api/explore?path=" + cfg.home)[1])["items"])

    def test_the_licence_opens(self):
        self.assertIn("/licence.txt", json.loads(self.ask("/api/start")[1])["pages"])
        self.assertIn("GNU GENERAL PUBLIC LICENSE", self.ask("/licence.txt", token="")[1])

    def test_strange_input(self):
        self.assertEqual(self.ask("/api/nothing")[0], 404)
        self.assertEqual(self.ask("/api/trash", [1, 2])[0], 500)
        self.assertEqual(json.loads(self.ask("/api/plan", {"ids": "abc"})[1])["steps"], [])


class SmallThings(OnDemoHome):
    def test_versions_sort_as_numbers(self):
        self.assertEqual(sorted(["9.1", "10.0", "8.10", "8.9"], key=measure.version_key), ["8.9", "8.10", "9.1", "10.0"])

    def test_folder_explanations(self):
        self.assertIn("Chrome", folders.about(cfg.path("Library/Application Support/Google")))
        self.assertIsNone(folders.about(cfg.path("Projects")))


if __name__ == "__main__":
    unittest.main()
