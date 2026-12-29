#!/bin/bash
# Makes "dist/Mac Storage.app", which runs without Terminal or Python. Run it on a Mac:
#   ./packaging/build.sh
set -euo pipefail
cd "$(dirname "$0")/.."

[ "$(uname)" = Darwin ] || { echo "A Mac app can only be built on a Mac."; exit 1; }

python3 -m venv build/tools
build/tools/bin/pip install --quiet -r packaging/requirements.txt
build/tools/bin/pyinstaller --noconfirm --clean --workpath build/work --distpath dist packaging/mac-storage.spec

"dist/Mac Storage.app/Contents/MacOS/Mac Storage" --check

name="Mac-Storage-$(uname -m).zip"
ditto -c -k --keepParent "dist/Mac Storage.app" "dist/$name"
(cd dist && shasum -a 256 "$name" > "$name.sha256")
echo "Done: dist/$name"
