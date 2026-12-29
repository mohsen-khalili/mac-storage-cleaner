"""Moves one empty test file to the real Trash with Finder. Runs only on a Mac, and only when asked:

    MAC_STORAGE_CLEANER_REAL_TRASH=1 python3 -m unittest tests.test_real_mac
"""
import os
import sys
import tempfile
import unittest

from mac_storage_cleaner import measure, shell, trash
from mac_storage_cleaner.config import Config, cfg


@unittest.skipUnless(sys.platform == "darwin" and os.environ.get("MAC_STORAGE_CLEANER_REAL_TRASH"), "needs a Mac and MAC_STORAGE_CLEANER_REAL_TRASH=1")
class RealMac(unittest.TestCase):
    def setUp(self):
        self.addCleanup(cfg.__dict__.update, dict(cfg.__dict__))
        self.addCleanup(setattr, shell, "fake", shell.fake)
        cfg.__dict__.update(Config().__dict__)
        shell.fake = None

    def test_finder_moves_a_file_to_the_trash(self):
        os.makedirs(cfg.path("Downloads"), exist_ok=True)
        fd, path = tempfile.mkstemp(prefix='Mac Storage Cleaner test "file" ', suffix=".txt", dir=cfg.path("Downloads"))
        os.close(fd)
        result = trash.move([trash.offer(path)])[0]
        self.assertTrue(result["ok"], result["message"])
        self.assertFalse(os.path.lexists(path))

    def test_the_disk_and_the_apps_can_be_read(self):
        self.assertGreater(measure.disk()["total"], 0)
        self.assertTrue(measure.app_paths(["/Applications", "/System/Applications"]))


if __name__ == "__main__":
    unittest.main()
