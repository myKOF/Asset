#!/bin/sh
# preview.sh CLIP [sheet frames] [model]: render CLIP from exports/<model>.glb (default boss15) and build the
# half-speed GIF: qa/<clip>.gif for boss15, qa/<model>/<clip>.gif for another set (e.g. boss15_lv2)
set -e
cd "$(dirname "$0")/.."
B="/c/Program Files/Blender Foundation/Blender 5.2/blender.exe"
C="$1"; L=$(echo "$C" | tr 'A-Z' 'a-z'); M="${3:-boss15}"
if [ "$M" = boss15 ]; then Q=qa; else Q="qa/$M"; fi
mkdir -p "$Q/$L"
find "$Q/$L" -maxdepth 1 -name '*.png' -delete
"$B" -b --factory-startup --python-exit-code 1 -P tools/render.py -- "$(pwd)/exports/$M.glb" "$(pwd)/$Q/$L" "$C" 2>&1 | grep -E "RENDER_OK|rror" || true
python tools/gif.py "$Q/$L" "$Q/$L.gif"
if [ -n "$2" ]; then python tools/gif.py "$Q/$L" "$Q/${L}_sheet.png" sheet "$2"; fi
