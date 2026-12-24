"""Red panda. Run: blender --background --python studio/blender/panda.py -- --out panda.png --set head_yaw=20"""

import sys
from pathlib import Path

sys.dont_write_bytecode = True

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))

from cast import stage  # noqa: E402
from cast.cli import main  # noqa: E402
from cast.deform import Bend, rounded  # noqa: E402
from cast.face import Eye, Mouth, tube  # noqa: E402
from cast.geometry import (  # noqa: E402
    affine, apply, blob, both, capsule, carve, ellipsoid, join, mesh_from, mix, rgb, rot, sided, smoothstep, unit, vec,
)
from cast.rig import Character  # noqa: E402

RUSSET = rgb("#b53e0c")
AMBER = rgb("#dc7326")
DEEP = rgb("#7c260c")
CREAM = rgb("#fff0dc")
COCOA = rgb("#6a3a2a")
NIGHT = rgb("#2a1512")

PEACH = mix(mix(AMBER, RUSSET, 0.10), CREAM, 0.20)  # closed lids

EYE = dict(center=(0.262, -0.335, -0.02), radii=(0.168, 0.130, 0.182), outward=17, up=2)
MUZZLE = (0.0, -0.44, -0.175)
MOUTH = 0.124  # half width
TAIL = 1.05


# --- head -------------------------------------------------------------------


def head_surface(p):
    q = both(p)
    d = ellipsoid(q, (0, 0.06, 0.06), (0.56, 0.50, 0.46))
    d = join(d, ellipsoid(q, (0.27, 0.03, 0.19), (0.27, 0.36, 0.25)), 0.10)
    d = join(d, ellipsoid(q, (0.33, -0.06, -0.09), (0.26, 0.30, 0.21)), 0.16)
    d = join(d, ellipsoid(q, (0, -0.20, -0.23), (0.23, 0.26, 0.18)), 0.16)
    d = join(d, ellipsoid(q, MUZZLE, (0.205, 0.165, 0.130)), 0.09)
    d = join(d, ellipsoid(q, (0.24, -0.34, 0.215), (0.13, 0.09, 0.07)), 0.10)
    socket = vec(*EYE["radii"]) * vec(1.07, 1.03, 1.07)
    return carve(d, ellipsoid(q, EYE["center"], socket, rot("z", EYE["outward"])), 0.03)


def mouth_line(u):
    a = np.abs(u)
    return -0.210 - 0.020 * np.sin(np.pi * np.minimum(a * 1.05, 1)) + 0.052 * a**2


def eye_distance(p):
    """Distance from the nearer eye centre in eye radii, seen from the front."""
    q = (both(p) - vec(*EYE["center"])) @ rot("z", EYE["outward"])
    d = np.linalg.norm(q[:, [0, 2]] / vec(EYE["radii"][0], EYE["radii"][2]), axis=1)
    return np.where(q[:, 1] < 0.12, d, 9.0)


def head_style(p, n):
    q = both(p)
    y, z = p[:, 1], p[:, 2]
    front = 1 - smoothstep(-0.25, 0.10, y)
    e = eye_distance(p)

    color = mix(RUSSET, AMBER, 0.55 * smoothstep(0.15, 0.55, z) * front)
    color = mix(color, DEEP, 0.35 * smoothstep(-0.05, -0.4, z) * smoothstep(-0.1, 0.2, y))
    cheek = blob(q, (0.46, -0.22, -0.11), (0.215, 0.36, 0.160), 0.20, rot("y", -8))
    muzzle = blob(q, (0, -0.52, -0.175), (0.222, 0.26, 0.152), 0.10)
    brow = blob(q, (0.262, -0.36, 0.265), (0.108, 0.22, 0.066), 0.20, rot("y", 18))
    tear = blob(q, (0.265, -0.38, -0.22), (0.085, 0.25, 0.20), 0.25, rot("y", -18))
    color = mix(color, DEEP, 0.75 * tear)
    color = mix(color, DEEP, 0.7 * (1 - smoothstep(1.02, 1.40, e)))
    color = mix(color, CREAM, np.maximum.reduce([cheek, muzzle, brow]))

    tuft = blob(q, (0.56, -0.08, -0.10), (0.18, 0.28, 0.17), 0.6)
    crown = blob(p, (0.02, -0.10, 0.52), (0.12, 0.20, 0.14), 0.7)
    away = unit((p - sided(p, *EYE["center"])) * vec(1, 0.2, 1))
    flow = mix(unit(p - vec(0, -0.95, -0.06)), unit(p * vec(0.6, 0, 0) + vec(0, 0, -1)), smoothstep(0.05, 0.40, y))
    comb = mix(flow, away, 0.75 * (1 - smoothstep(1.0, 1.7, e)))
    comb = comb + tuft[:, None] * sided(p, 0.8, 0.15, -0.30) + crown[:, None] * vec(0.55, -0.45, 0.9)

    length = mix(0.120, 0.055, front)
    length = mix(length, 0.040, np.maximum(muzzle, 0.6 * brow)) + 0.12 * tuft + 0.15 * crown
    length = length * mix(0.30, 1.0, smoothstep(1.05, 1.75, e))
    length = np.where(e < 1.0, 0, length)
    nose = np.linalg.norm((p - vec(0, -0.60, -0.095)) / vec(0.075, 0.2, 0.055), axis=1)
    length = length * smoothstep(0.9, 1.6, nose)
    u = p[:, 0] / MOUTH
    lip = np.abs(z - mouth_line(np.clip(u, -1, 1))) + 0.1 * np.maximum(np.abs(u) - 1, 0)
    length = length * mix(1, mix(0.25, 1, smoothstep(0.006, 0.05, lip)), muzzle)
    return dict(
        color=color, comb=comb, length=length, wild=0.10, clump=0.42 - 0.2 * muzzle + 0.45 * np.maximum(tuft, crown),
        lift=mix(46, 30, np.maximum(muzzle, front * 0.6)) + 18 * tuft + 26 * crown,
        settle=mix(16, 8, front) + 14 * tuft + 30 * crown,
        keep=np.where((lip < 0.006) & (muzzle > 0.5), 0, 1),
    )


def nose_surface(p):
    q = both(p)
    d = ellipsoid(q, (0.026, -0.600, -0.080), (0.046, 0.045, 0.034))
    d = join(d, ellipsoid(q, (0, -0.600, -0.108), (0.030, 0.038, 0.028)), 0.03)
    return carve(d, ellipsoid(q, (0.030, -0.642, -0.098), (0.011, 0.018, 0.007)), 0.01)


def ear_surface(p):
    d = ellipsoid(p, (0, 0.0, 0.15), (0.175, 0.075, 0.185))
    d = join(d, ellipsoid(p, (0.02, 0.01, 0.27), (0.085, 0.045, 0.085)), 0.10)
    return carve(d, ellipsoid(p, (0.0, -0.085, 0.155), (0.128, 0.085, 0.150)), 0.03)


def ear_style(p, n):
    x, y, z = p.T
    inside = blob(p, (0.0, -0.075, 0.155), (0.135, 0.10, 0.158), 0.10) * (n[:, 1] < 0.35)
    rim = np.linalg.norm(p[:, [0, 2]] - vec(0, 0.15), axis=1)
    edge = smoothstep(0.105, 0.150, rim) * smoothstep(0.05, -0.01, y)
    root = inside * smoothstep(0.13, 0.03, z)
    color = mix(mix(RUSSET, DEEP, 0.4), CREAM, edge)
    color = mix(mix(color, NIGHT * 1.3, inside), CREAM, root)
    comb = np.stack([x * 1.2, 0 * y - 0.1, 0 * z + 0.35], 1) + vec(0, 0, 0.6) * inside[:, None]
    return dict(
        color=color, comb=comb + root[:, None] * vec(0, -0.6, 0.6), clump=0.6, wild=0.12,
        length=0.050 + 0.030 * edge - 0.022 * inside + 0.09 * root,
        lift=34 + 12 * edge + 20 * root, settle=12 + 14 * edge,
    )


# --- body -------------------------------------------------------------------


def torso_surface(p):
    d = ellipsoid(p, (0, 0.02, 0.34), (0.355, 0.32, 0.25))
    return join(d, ellipsoid(p, (0, 0.03, 0.58), (0.27, 0.235, 0.22)), 0.18)


def torso_style(p, n):
    q = both(p)
    bib = blob(q, (0, -0.28, 0.60), (0.18, 0.28, 0.16), 0.22)
    color = mix(RUSSET, DEEP, 0.55 * smoothstep(0.52, 0.12, p[:, 2]))
    color = mix(color, CREAM, bib)
    comb = vec(0, 0, -1) + p * vec(0.35, 0, 0) + 0.3 * bib[:, None] * vec(0, -1, 0)
    return dict(color=color, comb=comb, length=0.075 + 0.05 * bib, lift=40.0, settle=14 + 4 * bib, clump=0.35 + 0.15 * bib)


def arm_surface(p):
    d = capsule(p, (0, 0, 0.02), (0, 0, -0.30), 0.098, 0.088)
    d = join(d, ellipsoid(p, (0, -0.01, -0.36), (0.108, 0.10, 0.105)), 0.06)
    for x, y, z in ((-0.058, -0.03, -0.435), (0.0, -0.035, -0.452), (0.058, -0.03, -0.435)):
        d = join(d, ellipsoid(p, (x, y, z), (0.040, 0.046, 0.044)), 0.025)
    return d


PALM = [((0, 0.078, -0.352), (0.056, 0.034, 0.046))] + [
    ((x, 0.040, z), (0.024, 0.030, 0.024)) for x, z in ((-0.060, -0.432), (0, -0.452), (0.060, -0.432))
]
SOLE = [((0.012, -0.045, -0.286), (0.070, 0.074, 0.022))] + [
    ((x, y, -0.268), (0.028, 0.030, 0.026)) for x, y in ((-0.058, -0.198), (0.012, -0.220), (0.080, -0.196))
]


def pad_surface(pads):
    return lambda p: np.minimum.reduce([ellipsoid(p, c, r) for c, r in pads])


def bare(p, pads):
    """0 on the pads, 1 on fur."""
    return smoothstep(0.0, 0.022, pad_surface(pads)(p))


def arm_style(p, n):
    s = -p[:, 2]
    return dict(
        color=mix(RUSSET, COCOA, smoothstep(0.10, 0.24, s)), comb=np.tile(vec(0, 0, -1), (len(p), 1)),
        length=mix(0.075, 0.032, smoothstep(0.15, 0.40, s)) * bare(p, PALM), lift=34.0, settle=10.0, clump=0.35 - 0.25 * smoothstep(0.2, 0.36, s), wild=0.10,
    )


def leg_surface(p):
    d = capsule(p, (0, 0, 0.02), (0, 0, -0.17), 0.128, 0.112)
    d = join(d, ellipsoid(p, (0.012, -0.065, -0.212), (0.122, 0.165, 0.082)), 0.07)
    for x, y in ((-0.058, -0.190), (0.012, -0.212), (0.080, -0.188)):
        d = join(d, ellipsoid(p, (x, y, -0.225), (0.043, 0.046, 0.055)), 0.025)
    return d


def leg_style(p, n):
    low = smoothstep(-0.05, -0.2, p[:, 2])
    return dict(
        color=mix(DEEP, COCOA, smoothstep(0.08, -0.04, p[:, 2])), comb=mix(vec(0, 0, -1), vec(0, -1, -0.15), low[:, None]),
        length=mix(0.07, 0.030, low) * bare(p, SOLE), lift=32.0, settle=8.0, clump=0.35 - 0.25 * low, wild=0.10,
    )


# --- tail -------------------------------------------------------------------


def tail_surface(p):
    d = capsule(p, (0, 0, 0.0), (0, 0, 0.45), 0.055, 0.100)
    return join(d, capsule(p, (0, 0, 0.45), (0, 0, TAIL - 0.09), 0.100, 0.085), 0.10)


def tail_color(s, pairs):
    """Alternating bands along 0..1."""
    return mix(RUSSET, mix(CREAM, AMBER, 0.18), smoothstep(-0.12, 0.12, np.sin(2 * np.pi * pairs * s)))


def tail_style(p, n):
    s = np.clip(p[:, 2] / TAIL, 0, 1)
    return dict(
        color=mix(tail_color(s, 4.5), COCOA, smoothstep(0.90, 0.94, s)), comb=np.tile(vec(0, 0, 1), (len(p), 1)),
        length=0.075 + 0.045 * np.sin(np.pi * s), lift=52.0, settle=22.0, clump=0.6,
    )


def lid_color(lam, off, sign, shut):
    """Like the fur around it while the eye is open, pale when it closes, so that the lash line stands out."""
    awake = mix(mix(RUSSET, AMBER, 0.15), mix(RUSSET, DEEP, 0.7), smoothstep(16, 52, off))
    pale = PEACH if sign > 0 else mix(PEACH, AMBER, 0.7)
    fade = smoothstep(26, 74, off + 0.25 * np.abs(lam)) if sign > 0 else smoothstep(4, 60, off)
    asleep = mix(pale, mix(RUSSET, AMBER, 0.45), fade)
    return mix(awake, asleep, shut)


class Panda(Character):
    name = "panda"
    toe = 0.55
    size = 1.04
    lash_color = NIGHT * 0.55
    lip_color = NIGHT * 0.8
    ear_base, ear_lean, ear_swivel = (0.385, 0.04, 0.335), 30, -16
    # centre and reach of the areas that move: mouth corner, cheek, inner and outer brow
    ear_marks = ((0, 0, 0.02), (0, 0, 0.36))  # root and tip
    chin, hat_level, sole_at = (0, -0.42, -0.31), 0.47, (0.012, -0.065, -0.294)
    face = dict(
        corner=((0.130, -0.57, -0.175), (0.065, 0.2, 0.055)), cheek=((0.27, -0.42, -0.24), (0.13, 0.22, 0.09)),
        inner=((0.17, -0.42, 0.24), (0.09, 0.2, 0.09)), outer=((0.36, -0.36, 0.23), (0.10, 0.2, 0.09)),
    )
    rim_color = DEEP * 0.35
    lid_skin = DEEP * 0.8
    lid_skin_shut = mix(PEACH, RUSSET, 0.55) * 0.75
    blush_color = rgb("#ff6a4e")
    blush_spot = ((0.40, -0.40, -0.17), (0.155, 0.30, 0.115))
    pad_color = rgb("#d98a78")
    lid_hairs = 9000
    iris = dict(
        iris=61, pupil=0.56, glow=0.16, dark=rgb("#30100a"), light=rgb("#c8641c"), spark=rgb("#ffb04a"),
        rim=rgb("#1d0b07"), black=rgb("#070303"), white=rgb("#f0e2d8"), corner=rgb("#8a5040"),
    )
    # name: (moves with the head, middle of the hand, fingers point to, palm faces, elbow bends to)
    targets = {
        "mouth": (True, (0.135, -0.64, -0.345), (-0.45, -0.15, 1), (0.2, 1, 0.3), (0.7, -0.2, -1)),
        "cheek": (True, (0.43, -0.50, -0.33), (-0.05, 0, 1), (-0.4, 1, 0), (1, 0, -0.8)),
        "eyes": (True, (0.262, -0.62, -0.01), (-0.35, 0, 1), (0, 1, 0), (1, -0.1, -0.6)),
        "ear": (True, (0.665, -0.12, 0.30), (-0.12, -0.1, 1), (-0.5, -1, 0), (1, 0, -0.5)),
        "up": (True, (0.68, -0.32, 0.08), (0.30, -0.1, 1), (0, -1, 0), (1, -0.1, -0.8)),
        "wave": (True, (0.70, -0.34, -0.08), (0.70, -0.1, 1), (0, -1, 0), (0.8, -0.1, -1)),
        "side": (True, (0.78, -0.26, -0.20), (0.9, -0.1, 0.8), (0, -1, 0), (0.3, -0.1, -1)),
        "chest": (False, (0.066, -0.45, 0.475), (-0.12, -0.2, 1), (-1, 0.3, 0), (1, -0.1, -0.8)),
        "belly": (False, (0.105, -0.40, 0.36), (-1, -0.2, -0.45), (0, 1, 0.2), (1, 0.1, 0)),
        "pillow": (None, (0.34, -0.86, 0.43), (-0.35, -1, -0.45), (0, 0.4, -1), (0.4, 0.2, -1)),
    }

    def __init__(self):
        fur = dict(length=0.30, color=lid_color)
        lash = dict(upper=0.0125, lower=0.0045, close=1.35, flicks=((44, 18, 0.20), (58, 20, 0.24)))
        self.eye_pair = [
            Eye(side, vec(*EYE["center"]) * vec(side, 1, 1), EYE["radii"], EYE["outward"], EYE["up"], 50, -50, fur, lash, 0.26)
            for side in (1, -1)
        ]
        self.mouth = Mouth(head_surface, MOUTH, mouth_line, 0.145, soft=0.25)
        self.mouth.oval = 0.45
        self.nose = mesh_from(nose_surface, (-0.1, -0.68, -0.16), (0.1, -0.53, -0.02), 0.006)

    def build_rest(self):
        verts, quads = mesh_from(head_surface, (-0.75, -0.75, -0.5), (0.75, 0.65, 0.62), 0.018)
        head = self.grow(head_surface, (verts, quads), head_style, 230_000, 1, 0.045)
        head["hair_low"] = self.mouth.below(head["points"][:, 0])
        verts, quads, low = self.mouth.split(verts, quads)
        head.update(verts=verts, quads=quads, low=low, skin=head_style(verts, None)["color"] * 0.62)

        def limb(surface, low, high, style, count, seed, locks=0.045):
            return self.grow(surface, mesh_from(surface, low, high, 0.014), style, count, seed, locks)

        return dict(
            head=head,
            torso=limb(torso_surface, (-0.45, -0.4, 0.0), (0.45, 0.42, 0.9), torso_style, 110_000, 2, 0.045),
            arm=limb(arm_surface, (-0.2, -0.2, -0.56), (0.2, 0.2, 0.2), arm_style, 40_000, 3),
            leg=limb(leg_surface, (-0.2, -0.32, -0.34), (0.2, 0.2, 0.2), leg_style, 40_000, 4),
            palm=dict(zip(("verts", "quads"), mesh_from(pad_surface(PALM), (-0.1, 0, -0.5), (0.1, 0.13, -0.28), 0.007))),
            sole=dict(zip(("verts", "quads"), mesh_from(pad_surface(SOLE), (-0.12, -0.28, -0.33), (0.14, 0.05, -0.22), 0.007))),
            ear=limb(ear_surface, (-0.25, -0.2, -0.1), (0.25, 0.2, 0.42), ear_style, 34_000, 5, 0.035),
            tail=limb(tail_surface, (-0.2, -0.2, -0.12), (0.2, 0.2, TAIL + 0.08), tail_style, 70_000, 6, 0.045),
        )

    def features(self, top, bottom):
        line = stage.skin_material("lip", self.lip_color, rough=0.5, specular=0.3)
        groove = mix(vec(0, -0.612, -0.125), top, np.linspace(0, 1, 9)[:, None]).astype(np.float32)
        self.solid("philtrum", tube(groove, 0.0075), line)
        shine = stage.skin_material("nose", rgb("#33191a"), rough=0.28, soft=0.25, specular=0.6, coat=0.35)
        self.solid("nose", self.nose, shine)

    def skeleton(self):
        """Curled up for the night: the back is a hill on the right, the chin rests on the tail."""
        super().skeleton()
        p = self.p
        if not p["curl"]:
            return
        self.world = self.world @ affine(None, (0.050, 0, 0.085))  # the tail lies on the ground, not its middle
        rise = 0.060 * p["breath"]
        hill = [(0.64, 0.20, 0.36), (0.52, 0.26, 0.50 + rise), (0.22, 0.24, 0.54 + rise), (-0.05, 0.16, 0.46)]
        self.torso = Bend(rounded(hill, 0.2), vec(0, -0.6, 0.8), (0, 0, 0.24), (0, 0, 1), 0.46, girth=np.full(32, 1.02 + 0.3 * rise))
        turn = rot("y", p["head_tilt"]) @ rot("z", p["head_yaw"]) @ rot("x", -p["head_pitch"])
        self.head = affine(turn * self.head_scale, (-0.17, -0.16, 0.71 + 0.5 * rise))

    def tucked_leg(self, side, tag):
        if side < 0:
            return
        way = rounded([(0.76, -0.02, 0.34), (0.78, -0.16, 0.26), (0.66, -0.30, 0.21)], 0.1)
        self.place("leg", Bend(way, vec(0, 0.5, 0.8), (0, 0, 0), (0, 0, -1), 0.20), f"leg-{tag}")
        # Lying down there are no soles: both ends of the line where the tail touches the ground.
        self.sole = {"l": apply(self.world, vec([0.70, -0.45, 0]))[0], "r": apply(self.world, vec([-0.55, -0.64, 0]))[0]}

    def tail_curve(self):
        if self.p["curl"]:
            around = [
                (0.60, 0.42, 0.26), (0.86, 0.20, 0.22), (0.84, -0.42, 0.19), (0.42, -0.72, 0.19),
                (-0.18, -0.80, 0.19), (-0.60, -0.64, 0.21), (-0.76, -0.36, 0.28),
            ]
            return rounded(around, 0.3, 33)
        side, sway, curl = self.p["tail_side"], self.p["tail_sway"], self.p["tail_curl"]
        away = 0.45 * (1 - abs(side))
        a = vec(0.02 * side, 0.20, self.pelvis[2])
        drop = self.p["tail_drop"]
        b = vec(0.55 * side + 0.1 * sway, 0.52 + away, 0.02 + 0.09 * drop)
        c = vec((0.86 - 0.04 * drop) * side + 0.14 * sway, 0.30 + 1.3 * away, 0.42 - 0.24 * drop)
        d = vec((0.70 - 0.18 * curl + 0.14 * drop) * side + 0.30 * sway, 0.24 + away, 0.86 - 0.06 * abs(sway) - 0.12 * curl - 0.52 * drop)
        t = np.linspace(0, 1, 33)[:, None]
        return ((1 - t) ** 3 * a + 3 * t * (1 - t) ** 2 * b + 3 * t * t * (1 - t) * c + t**3 * d).astype(np.float32)

    def extras(self):
        if self.p["tail"] <= 0:
            return
        girth = np.full(33, 1.15) if self.p["curl"] else None
        self.tail = self.tail_curve()
        self.place("tail", Bend(self.tail, vec(0, 1, 0), (0, 0, 0), (0, 0, 1), TAIL, girth=girth))

    def ring(self, middle=1.652, pairs=10):
        """The tail closed into a circle around the screen edge."""
        def surface(p):
            return np.hypot(np.linalg.norm(p[:, [0, 2]], axis=1) - middle, p[:, 1]) - 0.092

        def style(p, n):
            a = np.arctan2(p[:, 2], p[:, 0])
            along = np.stack([-np.sin(a), 0 * a, np.cos(a)], 1)
            return dict(color=tail_color(a / (2 * np.pi), pairs), comb=along, length=0.108, lift=44.0, settle=14.0, clump=0.6)

        w = middle + 0.15
        part = self.grow(surface, mesh_from(surface, (-w, -0.14, -w), (w, 0.14, w), 0.024), style, 90_000, 7)
        skin = stage.skin_material("skin", rough=0.8, specular=0.1)
        stage.add_mesh("ring", part["verts"], part["quads"], skin, part["skin"])
        stage.add_fur("ring-fur", part, stage.fur_material(), 0.0036)


if __name__ == "__main__":
    main(Panda())
