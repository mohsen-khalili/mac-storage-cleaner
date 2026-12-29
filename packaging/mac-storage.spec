# Builds "Mac Storage.app" with Python inside. Use packaging/build.sh, on a Mac.
import os
import sys

ROOT = os.path.dirname(SPECPATH)
sys.path[:0] = [ROOT, SPECPATH]
import notices
from mac_storage import __version__

a = Analysis([os.path.join(SPECPATH, "app.py")], pathex=[ROOT],
             datas=[(os.path.join(ROOT, "mac_storage", "web"), "mac_storage/web"), (os.path.join(ROOT, "LICENSE"), ".")])
NOTICES = os.path.join(ROOT, "build", "Third-party notices.txt")
notices.write(NOTICES, [source for _, source, _ in a.pure + a.binaries + a.scripts + a.datas])
a.datas += [("Third-party notices.txt", NOTICES, "DATA")]
exe = EXE(PYZ(a.pure), a.scripts, exclude_binaries=True, name="Mac Storage", console=False, upx=False)
files = COLLECT(exe, a.binaries, a.datas, name="Mac Storage", upx=False)
app = BUNDLE(files, name="Mac Storage.app", icon=os.path.join(SPECPATH, "icon.icns"), version=__version__,
             bundle_identifier="io.github.mac-storage", info_plist={
                 "LSMinimumSystemVersion": "13.0",
                 "NSHighResolutionCapable": True,
                 "NSHumanReadableCopyright": "Copyright © 2026 Mohsen Khalili. Free software under the GNU GPL, version 3.",
                 "NSAppTransportSecurity": {"NSAllowsLocalNetworking": True},
                 # What macOS shows when it asks the person for permission:
                 "NSAppleEventsUsageDescription": "Mac Storage asks Finder to move the items you chose to the Trash.",
                 "NSDesktopFolderUsageDescription": "To measure what is on your Desktop.",
                 "NSDocumentsFolderUsageDescription": "To measure what is in Documents and find copies.",
                 "NSDownloadsFolderUsageDescription": "To measure what is in Downloads and find old installers.",
             })
