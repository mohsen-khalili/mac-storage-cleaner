"""Where things are. Everything else asks `cfg`, so tests and --demo can use a made-up home."""
import os


class Config:
    def __init__(self):
        self.use_home(os.path.expanduser("~"))
        self.app_roots = ["/Applications", os.path.join(self.home, "Applications")]
        self.scale = 1  # --demo shows 1 MB on disk as 1 GB, so the sample stays small
        self.demo = False

    def use_home(self, home):
        self.home = os.path.realpath(home)
        self.lib = os.path.join(self.home, "Library")

    def path(self, *parts):
        return os.path.join(self.home, *parts)

    def short(self, path):
        """~/Downloads/x instead of the full path."""
        return "~" + path[len(self.home):] if path == self.home or path.startswith(self.home + os.sep) else path


cfg = Config()
