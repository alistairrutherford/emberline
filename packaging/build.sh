#!/bin/sh
# Builds dist/Emberline.app
set -e
cd "$(dirname "$0")/.."
mkdir -p build
uv run python packaging/make_icon.py build/Emberline.icns
uv run pyinstaller --noconfirm --log-level WARN --distpath dist --workpath build/work packaging/emberline.spec
echo "Built dist/Emberline.app ($(du -sh dist/Emberline.app | cut -f1))"
