#!/bin/sh
# Draws Ringo, Olive, the hats and the helpers from nothing but these scripts. About ten minutes on a fast Mac.
#
#     sh studio/blender/build.sh [output folder]
#
# BLENDER may point to Blender 5.3, PYTHON to a Python with numpy and Pillow. RAW keeps the raw renders.
set -e
cd "$(dirname "$0")"
root=$(cd ../.. && pwd)
out=${1:-$root/build/cast}
BLENDER=${BLENDER:-blender}
PYTHON=${PYTHON:-$root/build/venv/bin/python}
raw=${RAW:-$(mktemp -d)}
export PYTHONDONTWRITEBYTECODE=1
mkdir -p "$out"

"$PYTHON" make_poses.py

draw() {
    "$BLENDER" --background --python-exit-code 1 --python "$1.py" -- \
        --poses "poses-$1.json" --out "$raw/$1" --anatomy "$raw/$1.json" --samples 128 | grep '^FRAME'
    "$PYTHON" finish.py poses "$raw" "$1" "$out"
    "$PYTHON" finish.py film "$out" "$1"
    "$PYTHON" finish.py check "$out" "$1"
}

draw panda & panda=$!
draw owl & owl=$!
wait $panda
wait $owl
"$BLENDER" --background --python-exit-code 1 --python props.py -- "$raw/props" | grep '^FRAME'
"$PYTHON" finish.py props "$raw/props" "$out/props"
