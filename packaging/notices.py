"""Collects the licences of everything the Mac app carries, for "Third-party notices.txt". The spec file calls it.

Each package brings its own licence file. The few that don't are in SAME_AS and OWN_FILES. Python's file also covers
the libraries inside Python, such as OpenSSL, libffi and expat. SQLite and liblzma are free of any such duty.
"""
import os
import sys
from importlib import metadata

HERE = os.path.dirname(os.path.abspath(__file__))
SAME_AS = {name: "pyobjc-framework-Cocoa" for name in
           ("pyobjc-core", "pyobjc-framework-Security", "pyobjc-framework-UniformTypeIdentifiers")}
OWN_FILES = {"proxy_tools": "proxy_tools.txt"}
PYTHON_LIBRARIES = ("libssl", "libcrypto", "libsqlite3", "libffi", "liblzma", "libz", "libexpat", "libmpdec")
INTRO = """Mac Storage Cleaner is free software under the GNU General Public License, version 3. See LICENSE.

The Mac app also carries the software below. Each part keeps its own licence, and all of them fit with the GPL.
"""


def packages_of(paths):
    """The installed packages that these files come from."""
    owners, found, strangers = metadata.packages_distributions(), {"pyinstaller"}, []
    for path in paths:
        if "site-packages" + os.sep in path:
            top = path.split("site-packages" + os.sep)[-1].split(os.sep)[0].split(".")[0]
            found.update(owners.get(top) or [])
            if top not in owners:
                strangers.append(path)
        elif os.path.basename(path).startswith("lib") and not os.path.basename(path).startswith(PYTHON_LIBRARIES):
            strangers.append(path)
    return sorted(found, key=str.lower), strangers


def licence_text(package):
    if package in OWN_FILES:
        with open(os.path.join(HERE, "notices", OWN_FILES[package]), encoding="utf-8") as f:
            return f.read()
    files = metadata.files(SAME_AS.get(package, package)) or []
    texts = [f.locate().read_text(encoding="utf-8") for f in files
             if ".dist-info" in str(f) and f.name.upper().startswith(("LICEN", "COPYING", "NOTICE"))]
    return "\n\n".join(texts)


def write(target, paths):
    packages, strangers = packages_of(paths)
    texts = {f"{p} {metadata.version(p)}": licence_text(p) for p in packages}
    missing = [name for name, text in texts.items() if not text.strip()] + strangers
    with open(os.path.join(HERE, "notices", "python.txt"), encoding="utf-8") as f:
        texts[f"Python {sys.version.split()[0]} and the libraries inside it"] = f.read()
    print("In the app:", ", ".join(texts))
    if missing:
        problem = "No licence found for: " + ", ".join(missing) + ". See packaging/notices.py."
        if os.environ.get("CI"):
            raise SystemExit(problem)
        print(problem, "Fine for a build you keep, not for one you pass on.")
    os.makedirs(os.path.dirname(target), exist_ok=True)
    with open(target, "w", encoding="utf-8") as f:
        f.write(INTRO + "".join(f"\n\n{'=' * 78}\n{name}\n{'=' * 78}\n\n{text.strip()}\n" for name, text in texts.items()))
