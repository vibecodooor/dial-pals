"""Command line shared by both characters."""

import argparse
import json
import sys
import time
from pathlib import Path

import bpy

from . import anatomy, stage
from .rig import pose_list


def main(character):
    args = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    a = argparse.ArgumentParser(prog=character.name)
    a.add_argument("--set", nargs="*", default=[], metavar="NAME=VALUE", help="parameters of a single pose")
    a.add_argument("--poses", help="JSON file or string with one pose or several named poses")
    a.add_argument("--only", nargs="*", help="render only these names from --poses")
    a.add_argument("--out", required=True, help="PNG file, or a folder when --poses is used")
    a.add_argument("--scale", type=int, default=3, help="multiple of the 216 x 234 cell")
    a.add_argument("--samples", type=int, default=128)
    a.add_argument("--density", type=float, default=1.0, help="share of the hair, 0..1")
    a.add_argument("--clay", action="store_true", help="no hair, for checking shapes")
    a.add_argument("--portrait", type=int, default=0, metavar="SIZE", help="square hero picture instead of a cell")
    a.add_argument("--zoom", nargs=3, type=float, metavar=("X", "Z", "HEIGHT"), help="square close-up around a point")
    a.add_argument("--ring", action="store_true", help="tail as a closed ring, 360 x 360 (red panda only)")
    a.add_argument("--anatomy", metavar="FILE", help="also measure every pose and write the numbers as JSON")
    a.add_argument("--dry", action="store_true", help="measure only, do not render")
    a = a.parse_args(args)

    single = {}
    for item in a.set:
        name, value = item.split("=", 1)
        try:
            single[name] = float(value)
        except ValueError:
            single[name] = value
    poses = {k: {**v, **single} for k, v in pose_list(a.poses).items()} if a.poses else {"pose": single}
    if a.only:
        poses = {k: poses[k] for k in a.only}

    out = Path(a.out).resolve()
    stage.reset()
    numbers = {}
    for name, params in poses.items():
        start = time.time()
        stage.clear()
        if a.ring:
            character.ring()
            stage.ring_light()
            stage.camera(360 * a.scale, 360 * a.scale, (0, 0, 0), 3.6)
        else:
            character.pose(params, a.density, a.clay or a.dry)
            if a.anatomy:
                numbers[name] = anatomy.measure(character)
            stage.film_light()
            if a.zoom:
                x, z, high = a.zoom
                stage.camera(a.portrait or 600, a.portrait or 600, (x, 0, z), high)
            elif a.portrait:
                stage.camera(a.portrait, a.portrait, (0, 0, 1.02), 2.45)
            else:
                stage.cell_camera(a.scale)
        built = time.time()
        if a.dry:
            continue
        path = out / f"{name}.png" if a.poses else out
        path.parent.mkdir(parents=True, exist_ok=True)
        stage.render(path, a.samples)
        print(f"FRAME {name}: pose {built - start:.1f} s, render {time.time() - built:.1f} s, {path}", flush=True)
    if a.anatomy:
        Path(a.anatomy).parent.mkdir(parents=True, exist_ok=True)
        Path(a.anatomy).write_text(json.dumps(numbers, indent=1))
    bpy.ops.wm.quit_blender()
