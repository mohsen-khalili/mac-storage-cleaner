"""The one place that runs other programs. Everything run from here only reads."""
import os
import subprocess
from collections import namedtuple

Result = namedtuple("Result", "ok out")

# An app opened from Finder gets a very short PATH, so add the usual places for developer tools.
EXTRA_PATH = ["/opt/homebrew/bin", "/usr/local/bin", "/Applications/Docker.app/Contents/Resources/bin",
              os.path.expanduser("~/.docker/bin")]

# On a Mac without Apple's developer tools these are stubs that open an "install tools?" window.
NEEDS_DEVELOPER_TOOLS = {"git", "xcrun"}

fake = None  # --demo and the tests put a function here that answers instead of the real programs
_has_dev_tools = None


def run(args, timeout=60):
    if fake:
        return fake(args)
    if args[0] in NEEDS_DEVELOPER_TOOLS and not has_developer_tools():
        return Result(False, "Apple's command line developer tools are not installed.")
    env = dict(os.environ, GIT_OPTIONAL_LOCKS="0")
    env["PATH"] = os.pathsep.join([env.get("PATH", "/usr/bin:/bin:/usr/sbin:/sbin")] + EXTRA_PATH)
    try:
        r = subprocess.run(args, capture_output=True, text=True, errors="replace", timeout=timeout, env=env,
                           stdin=subprocess.DEVNULL)
        return Result(r.returncode == 0, (r.stdout if r.returncode == 0 else r.stdout + r.stderr).strip())
    except FileNotFoundError:
        return Result(False, f"“{args[0]}” is not installed.")
    except subprocess.TimeoutExpired:
        return Result(False, f"“{args[0]}” took too long to answer.")
    except OSError as err:
        return Result(False, str(err))


def has_developer_tools():
    global _has_dev_tools
    if _has_dev_tools is None:
        try:
            _has_dev_tools = subprocess.run(["xcode-select", "-p"], capture_output=True, timeout=10).returncode == 0
        except (OSError, subprocess.TimeoutExpired):
            _has_dev_tools = os.path.exists("/usr/bin/git") and not os.path.exists("/usr/bin/xcode-select")
    return _has_dev_tools
