#!/bin/sh
# preview.sh CLIP [sheet frames]: render CLIP from exports/boss15.glb into qa/<clip>/ and build qa/<clip>.gif
set -e
cd "$(dirname "$0")/.."
B="/c/Program Files/Blender Foundation/Blender 5.2/blender.exe"
C="$1"; L=$(echo "$C" | tr 'A-Z' 'a-z')
mkdir -p "qa/$L"
find "qa/$L" -maxdepth 1 -name '*.png' -delete
"$B" -b --factory-startup --python-exit-code 1 -P tools/render.py -- "$(pwd)/exports/boss15.glb" "$(pwd)/qa/$L" "$C" 2>&1 | grep -E "RENDER_OK|rror" || true
python tools/gif.py "qa/$L" "qa/$L.gif"
if [ -n "$2" ]; then python tools/gif.py "qa/$L" "qa/${L}_sheet.png" sheet "$2"; fi
