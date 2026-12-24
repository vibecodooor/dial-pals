"""Hats, bobbles and three little helpers, in the light of the film.

Run: blender --background --python studio/blender/props.py -- <raw folder> [name ...]
Writes raw renders and props.json with sizes, anchors and brim widths in final pixels.
"""

import json
import math
import sys
from pathlib import Path

sys.dont_write_bytecode = True

import bpy
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))

from bpy_extras.object_utils import world_to_camera_view  # noqa: E402
from mathutils import Vector  # noqa: E402

from cast import groom, stage  # noqa: E402
from cast.deform import Bend, rounded  # noqa: E402
from cast.face import ball, sheet, tube  # noqa: E402
from cast.geometry import (  # noqa: E402
    affine, apply, blob, both, capsule, ellipsoid, gradient, join, mesh_from, mix, rgb, rot, smoothstep, vec,
)

RED, WHITE = rgb("#d21f2b"), rgb("#fff8f0")
SKY, MILK = rgb("#7f9cf0"), rgb("#fff3df")
GOLD = rgb("#ffb42e")
HIGH = 1.5  # hats are lit where a head would be
ABOVE = 12  # degrees; hats are seen slightly from above
BRIM = (0.390, 0.315)  # middle of the brim, sideways and in depth
SKULL = 74.6  # pixels, the width under "hat" of the panda in pose 0


def put(name, surface, mesh, style, count, seed, locks, move, radius=0.0028):
    """Grow hair on a rest shape, move both into the world."""
    verts, quads = mesh
    hair = groom.comb(surface, mesh, style, count, seed, locks)
    tint = np.asarray(style(verts, gradient(surface, verts))["color"], np.float32) * 0.75
    stage.add_mesh(name, move(verts), quads, stage.skin_material("cloth", rough=0.9, specular=0.1), tint)
    shape = hair["points"].shape
    hair["points"] = move(hair["points"].reshape(-1, 3)).reshape(shape)
    stage.add_fur(f"{name}-fur", hair, stage.fur_material(gloss=0.5), radius)


def lift(p):
    return apply(affine(None, (0, 0, HIGH)), p)


def brim(name, color, thick, fluff, count=60_000):
    """A soft roll around the skull."""
    def surface(p):
        q = p / vec(BRIM[0], BRIM[1], 1)
        around = (np.linalg.norm(q[:, :2], axis=1) - 1) * 0.5 * sum(BRIM)
        return np.hypot(around, p[:, 2] / 1.25) - thick

    def style(p, n):
        a = np.arctan2(p[:, 1], p[:, 0])
        comb = np.stack([-np.sin(a), np.cos(a), 0 * a], 1) * 0.5 + vec(0, 0, -0.6)
        return dict(color=np.tile(color, (len(p), 1)), comb=comb, length=fluff, lift=58.0, settle=26.0, clump=0.55, wild=0.35)

    size = BRIM[0] + thick + 0.03
    put(name, surface, mesh_from(surface, (-size, -size, -0.16), (size, size, 0.16), 0.014), style, count, 3, 0.04, lift, 0.0034)


def cap(name, way, length, color, seed):
    """A cloth cone that follows a line; returns its tip."""
    def surface(p):
        d = capsule(p * vec(1, 1.22, 1), (0, 0, 0.0), (0, 0, length), 0.382, 0.030)
        fold = 0.010 * np.sin(p[:, 2] * 26 + 3 * p[:, 0]) * smoothstep(0.15, 0.45, p[:, 2]) * smoothstep(length, 0.7 * length, p[:, 2])
        return np.maximum(d + fold, -p[:, 2] - 0.02) * 0.9

    def style(p, n):
        return dict(color=color(p), comb=np.tile(vec(0, 0, 1), (len(p), 1)), length=0.024, lift=30.0, settle=12.0, clump=0.15, wild=0.25)

    curve = rounded(way, 0.24, 40)
    bend = Bend(curve, vec(1, 0, 0), (0, 0, 0), (0, 0, 1), length)
    mesh = mesh_from(surface, (-0.46, -0.4, -0.05), (0.46, 0.4, length + 0.06), 0.013)
    put(name, surface, mesh, style, 90_000, seed, 0.03, lambda p: lift(bend(p)), 0.0030)
    return lift(curve[-1:])[0]


def santa():
    way = [(0, 0, 0), (0.02, 0.02, 0.20), (0.24, 0.02, 0.38), (0.52, 0, 0.24), (0.63, -0.03, -0.06)]
    tip = cap("santa", way, 0.86, lambda p: mix(RED * 0.72, RED, smoothstep(0.05, 0.4, p[:, 2])), 5)
    brim("santa-brim", WHITE, 0.066, 0.055)
    return tip


def nightcap():
    def stripes(p):
        return mix(SKY, MILK, smoothstep(-0.10, 0.10, np.sin(p[:, 2] * 2 * np.pi / 0.21 - 0.7)))

    way = [(0, 0, 0), (0.02, 0.02, 0.18), (0.22, 0.02, 0.34), (0.50, 0, 0.26), (0.66, -0.05, 0.0), (0.69, -0.09, -0.16)]
    tip = cap("nightcap", way, 1.02, stripes, 6)
    brim("nightcap-brim", mix(MILK, SKY, 0.12), 0.060, 0.026)
    return tip


def party():
    colors = [rgb(c) for c in ("#ffc83a", "#fff4e2", "#ff5a6a", "#fff4e2", "#22b8a6", "#fff4e2")]
    height, wide, deep = 0.60, 0.400, 0.330
    t, a = np.meshgrid(np.linspace(0, 1, 260), np.linspace(0, 2 * np.pi, 361), indexing="ij")
    r = (1 - t) * 0.985 + 0.015
    points = np.stack([np.cos(a) * r * wide, np.sin(a) * r * deep, t * height], -1)
    verts, quads = sheet(points)
    turn = ((a / (2 * np.pi) + 0.55 * t) * 12 + 0.35).ravel()
    tint = np.array(colors)[np.floor(turn).astype(int) % 6].astype(np.float32)
    stage.add_mesh("party", lift(verts), quads, stage.skin_material("card", rough=0.38, specular=0.5, coat=0.15), tint)

    def surface(p):
        q = p / vec(wide, deep, 1)
        return np.hypot((np.linalg.norm(q[:, :2], axis=1) - 1) * 0.5 * (wide + deep), p[:, 2]) - 0.026

    def style(p, n):
        a = np.arctan2(p[:, 1], p[:, 0])
        tone = 0.5 + 0.5 * np.sin(a * 34)
        return dict(color=mix(GOLD, rgb("#ffe08a"), tone), comb=np.stack([np.cos(a), np.sin(a), 0 * a - 0.5], 1), length=0.050,
                    lift=62.0, settle=40.0, clump=0.8, wild=0.3)

    put("party-trim", surface, mesh_from(surface, (-0.50, -0.42, -0.06), (0.50, 0.42, 0.06), 0.010), style, 26_000, 9, 0.03, lift, 0.0038)
    return vec(0, 0, HIGH + height)


def snowball():
    def surface(p):
        return np.linalg.norm(p, axis=1) - 0.058

    def style(p, n):
        return dict(color=np.tile(WHITE, (len(p), 1)), comb=p + vec(0.02, 0, -0.03), length=0.050, lift=72.0, settle=50.0, clump=0.6, wild=0.5)

    put("snowball", surface, mesh_from(surface, (-0.08,) * 3, (0.08,) * 3, 0.006), style, 16_000, 4, 0.022, lift, 0.0028)


def goldball():
    g = stage.Nodes("gold")
    place = g.add("ShaderNodeTexCoord").outputs["Object"]
    height = g.add("ShaderNodeSeparateXYZ", {0: place}).outputs[2]
    grain = g.add("ShaderNodeTexVoronoi", {"Vector": place, "Scale": 5.0}).outputs["Color"]
    bump = g.add("ShaderNodeBump", {"Strength": 0.8, "Distance": 0.25, "Height": grain}).outputs[0]
    spark = g.ramp(g.add("ShaderNodeTexVoronoi", {"Vector": place, "Scale": 3.4}).outputs["Distance"], 0.20, 0.08)
    body = g.blend(g.ramp(height, -0.9, 0.7), rgb("#e8860c"), rgb("#ffd34a"))
    gold = g.add(
        "ShaderNodeBsdfPrincipled",
        {"Base Color": body, "Metallic": 0.5, "Roughness": 0.28, "Normal": bump, "Emission Color": g.blend(spark, body, rgb("#fff6cf")),
         "Emission Strength": g.math("ADD", 0.28, g.math("MULTIPLY", spark, 0.8))},
    )
    stage.add_mesh("goldball", *ball(n=96), g.out(gold.outputs[0]), matrix=affine(np.eye(3) * 0.098, (0, 0, HIGH)))


# --- little helpers ---------------------------------------------------------


def chick(color, tilt=0.0, turn=0.0, wings=0.0):
    """A ball of down with eyes. The feet stand on z = GROUND."""
    ground = 0.80
    base = affine(np.eye(3) * 0.94, (0, 0, ground))
    body = base @ affine(rot("y", tilt) @ rot("z", turn), (0, 0, 0.170))
    deep = mix(color, color * vec(0.85, 0.62, 0.62), 0.7)

    def surface(p):
        return join(ellipsoid(p, (0, 0, -0.022), (0.128, 0.120, 0.112)), ellipsoid(p, (0, -0.005, 0.045), (0.112, 0.106, 0.098)), 0.06)

    def style(p, n):
        q = both(p)
        tuft = blob(p, (0, -0.01, 0.145), (0.015, 0.03, 0.04), 0.6)
        cheek = blob(q, (0.092, -0.085, -0.030), (0.026, 0.06, 0.018), 0.7)
        belly = blob(p, (0, -0.12, -0.065), (0.085, 0.08, 0.062), 0.6)
        tint = mix(mix(color, deep, smoothstep(0.0, -0.12, p[:, 2]) * 0.6), WHITE, 0.35 * belly)
        tint = mix(tint, rgb("#ff7f7a"), 0.75 * cheek)
        eye = np.linalg.norm((q - vec(0.057, -0.1, 0.022)) / vec(0.046, 0.1, 0.050), axis=1)
        length = (0.034 + 0.050 * tuft) * mix(0.25, 1.0, smoothstep(0.95, 1.6, eye))
        comb = vec(0, 0.15, -1) + p * vec(6, 2, 0) + tuft[:, None] * (p * vec(30, 0, 0) + vec(0.25, 0, 2.2))
        return dict(color=tint, comb=comb, length=np.where(eye < 0.9, 0, length), lift=46 + 30 * tuft, settle=22 + 36 * tuft, clump=0.45 + 0.4 * tuft, wild=0.22)

    put("chick", surface, mesh_from(surface, (-0.16, -0.15, -0.16), (0.16, 0.15, 0.17), 0.007), style, 60_000, 21, 0.022, lambda p: apply(body, p), 0.0021)

    def wing(p):
        return join(ellipsoid(p, (0, 0, -0.030), (0.020, 0.036, 0.044)), ellipsoid(p, (0, 0.012, -0.066), (0.012, 0.020, 0.020)), 0.02)

    def down(p, n):
        s = smoothstep(-0.02, -0.08, p[:, 2])
        return dict(color=mix(color, deep, 0.5 + 0.5 * s), comb=np.tile(vec(0, 0.3, -1), (len(p), 1)), length=0.024, lift=30.0, settle=8.0, clump=0.5)

    mesh = mesh_from(wing, (-0.04, -0.05, -0.10), (0.04, 0.05, 0.03), 0.005)
    for side in (1, -1):
        m = body @ affine(rot("y", -side * (24 + wings)) @ rot("z", 14 * side), (0.104 * side, -0.026, 0.008))
        put(f"wing{side}", wing, mesh, down, 9_000, 22, 0.02, lambda p, m=m: apply(m, p), 0.0021)
        look = dict(iris=78, pupil=0.62, glow=0.12, dark=rgb("#24120e"), light=rgb("#6a3a22"), spark=rgb("#b06a38"), rim=rgb("#120808"),
                    black=rgb("#060303"), white=rgb("#201010"), corner=rgb("#201010"))
        shine = [(vec(-0.36, -0.80, 0.46), 15, 21, 1.0), (vec(0.34, -0.86, -0.36), 7, 12, 0.7)]
        shine = [(d / np.linalg.norm(d), *rest) for d, *rest in shine]
        eye = body @ affine(rot("z", 22 * side) @ np.diag(vec(0.042, 0.022, 0.046)), (0.057 * side, -0.092, 0.022))
        stage.add_mesh(f"eye{side}", *ball(), stage.eye_material(f"iris{side}", vec(0, -1, 0), look, shine), matrix=eye)
        feet = stage.skin_material("foot", rgb("#ff9a4a"), rough=0.45, soft=0.4, specular=0.4)
        for angle in (-32, 0, 32):
            toe = rot("z", angle) @ vec(0, -0.044, 0)
            path = np.linspace(vec(0.046 * side, -0.030, 0.026), vec(0.046 * side, -0.036, 0.010) + toe, 9)
            stage.add_mesh("toe", *tube(apply(base, path), 0.0105), feet)
        stage.add_mesh("shin", *tube(apply(base, np.linspace(vec(0.046 * side, -0.02, 0.075), vec(0.046 * side, -0.034, 0.012), 5)), 0.010), feet)

    def beak(p):
        return join(ellipsoid(p, (0, -0.118, -0.004), (0.021, 0.022, 0.012)), ellipsoid(p, (0, -0.136, -0.009), (0.009, 0.012, 0.008)), 0.012)

    verts, quads = mesh_from(beak, (-0.04, -0.17, -0.02), (0.04, -0.08, 0.04), 0.003)
    stage.add_mesh("beak", apply(body, verts), quads, stage.skin_material("beak", rgb("#ff8a3c"), rough=0.35, soft=0.4, specular=0.5))
    return vec(0, -0.06, ground)


HELPERS = {
    "chick-cream": dict(color=rgb("#ffe39a"), tilt=-4, turn=6),
    "chick-pink": dict(color=rgb("#ff9fba"), tilt=5, turn=-7, wings=6),
    "chick-mint": dict(color=rgb("#86e6c0"), wings=18),
}
# name: (maker, size in pixels, where the anchor lies in the picture, camera above in degrees)
PROPS = {
    "santa": (santa, (128, 96), (54, 79), ABOVE), "nightcap": (nightcap, (136, 100), (54, 80), ABOVE), "party": (party, (100, 112), (50, 98), ABOVE),
    "snowball": (snowball, (21, 21), (10.5, 10.5), 0), "goldball": (goldball, (21, 21), (10.5, 10.5), 0),
    **{name: (lambda look=look: chick(**look), (34, 45), (17, 43), 0) for name, look in HELPERS.items()},
}


def pixel(point, size):
    scene = bpy.context.scene
    bpy.context.view_layer.update()
    v = world_to_camera_view(scene, scene.camera, Vector([float(x) for x in point]))
    return [round(v.x * size[0], 1), round((1 - v.y) * size[1], 1)]


def main():
    out, *names = sys.argv[sys.argv.index("--") + 1 :]
    out = Path(out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    stage.reset()
    facts = {}
    for name in names or PROPS:
        make, size, anchor, above = PROPS[name]
        stage.clear()
        mark = make()
        stage.film_light(1.4 if name == "snowball" else 1.0)
        home = vec(0, 0, HIGH - 0.05 * bool(above)) if mark is None or above else mark  # the lower edge of a brim
        scale = 4 if above else 8
        # The camera is moved so that the anchor falls on its pixel.
        a = math.radians(above)
        right, up = np.array([1.0, 0, 0]), np.array([0, math.sin(a), math.cos(a)])
        dx, dy = (size[0] / 2 - anchor[0]) / stage.UNIT, (anchor[1] - size[1] / 2) / stage.UNIT
        stage.camera(size[0] * scale, size[1] * scale, home + right * dx + up * dy, size[1] / stage.UNIT, above=above)
        fact = {"file": f"{name}.png", "size": list(size), "anchor": pixel(home, size)}
        if above:
            fact["width"] = SKULL
            fact["tip"] = pixel(mark, size)
        facts[name] = fact
        stage.render(out / f"{name}.png", 160)
        print(f"FRAME {name} {fact}", flush=True)
    known = out / "props.json"
    old = json.loads(known.read_text()) if known.exists() else {}
    known.write_text(json.dumps({k: {**old, **facts}[k] for k in PROPS if k in {**old, **facts}}, indent=1) + "\n")
    bpy.ops.wm.quit_blender()


if __name__ == "__main__":
    main()
