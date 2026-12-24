"""Owl. Run: blender --background --python studio/blender/owl.py -- --out owl.png --set head_yaw=20"""

import sys
from pathlib import Path

sys.dont_write_bytecode = True

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))

from cast import stage  # noqa: E402
from cast.cli import main  # noqa: E402
from cast.face import Eye, Mouth  # noqa: E402
from cast.geometry import (  # noqa: E402
    affine, apply, blob, both, capsule, carve, ellipsoid, join, mesh_from, mix, rgb, rot, sided, smoothstep, unit, vec,
)
from cast.rig import Character  # noqa: E402

PLUM = rgb("#713356")
DUSK = rgb("#421c37")
ROSE = rgb("#d391a4")
IVORY = rgb("#fff1e0")
BLUSH = rgb("#ff9f86")
CORAL = rgb("#f58b4c")
INK = rgb("#241026")

EYE = dict(center=(0.236, -0.330, 0.0), radii=(0.186, 0.130, 0.196), outward=15, up=1)
MOUTH = 0.098  # half width of the beak opening


# --- head -------------------------------------------------------------------


def head_surface(p):
    q = both(p)
    d = ellipsoid(q, (0, 0.05, 0.05), (0.57, 0.48, 0.47))
    d = join(d, ellipsoid(q, (0.26, -0.13, -0.10), (0.30, 0.27, 0.27)), 0.14)
    d = join(d, ellipsoid(q, (0, -0.30, -0.15), (0.17, 0.11, 0.14)), 0.10)
    d = join(d, ellipsoid(q, (0.22, -0.26, 0.24), (0.19, 0.10, 0.11)), 0.18)
    socket = vec(*EYE["radii"]) * vec(1.07, 1.03, 1.07)
    return carve(d, ellipsoid(q, EYE["center"], socket, rot("z", EYE["outward"])), 0.03)


def eye_distance(p):
    """Distance from the nearer eye centre in eye radii, seen from the front."""
    q = (both(p) - vec(*EYE["center"])) @ rot("z", EYE["outward"])
    d = np.linalg.norm(q[:, [0, 2]] / vec(EYE["radii"][0], EYE["radii"][2]), axis=1)
    return np.where(q[:, 1] < 0.12, d, 9.0)


def disc_distance(p):
    """1 on the edge of the heart-shaped face."""
    q = both(p)
    d = np.linalg.norm((q[:, [0, 2]] - vec(0.222, -0.015)) / vec(0.330, 0.365), axis=1)
    return np.where(q[:, 1] < 0.20, d, 9.0)


def head_style(p, n):
    q = both(p)
    y, z = p[:, 1], p[:, 2]
    e, d = eye_distance(p), disc_distance(p)
    face = 1 - smoothstep(0.90, 0.97, d)
    crown = np.maximum.reduce([blob(p, (x, -0.05, 0.52), (0.034, 0.075, 0.12), 0.7) for x in (-0.075, 0.0, 0.070)])
    edge = smoothstep(0.92, 1.00, d) * (1 - smoothstep(1.12, 1.80, d)) * (1 - smoothstep(-0.15, 0.15, y))
    arched = q + (1.8 * (q[:, 0] - 0.228) ** 2)[:, None] * vec(0, 0, 1)
    brow = blob(arched, (0.228, -0.36, 0.276), (0.110, 0.22, 0.021), 0.35, rot("y", 10))

    color = mix(PLUM, ROSE, 0.22 * smoothstep(0.30, 0.55, z))
    color = mix(color, DUSK, 0.9 * edge)
    color = mix(mix(color, IVORY, face), DUSK, brow)
    color = mix(color, BLUSH, blob(q, (0.41, -0.30, -0.205), (0.11, 0.2, 0.085), 0.6) * face)
    color = mix(color, mix(IVORY, ROSE, 0.2), 1 - smoothstep(1.0, 1.2, e))
    color = mix(color, ROSE, 0.7 * crown)

    ruff = edge * smoothstep(0.1, -0.25, z)
    away = unit((p - sided(p, *EYE["center"])) * vec(1, 0.2, 1))
    flow = mix(unit(p - vec(0, -0.9, 0.0)), unit(p * vec(0.6, 0, 0) + vec(0, 0, -1)), smoothstep(0.0, 0.35, y))
    comb = mix(flow, away, np.maximum(face, 0.6 * edge)) + brow[:, None] * sided(p, 1.2, 0, 0.25)
    comb = comb + crown[:, None] * (p * vec(11, 0, 0) + vec(-0.1, -0.5, 1.0))
    length = mix(0.095, 0.048, face) + 0.045 * edge + 0.04 * ruff + 0.012 * brow + 0.10 * crown
    length = length * mix(0.35, 1.0, smoothstep(1.0, 1.55, e))
    length = np.where(e < 1.0, 0, length)
    bridge = face * blob(p, (0, -0.42, 0.13), (0.13, 0.30, 0.20), 0.5)  # lies flat, or it glitters in the rim light
    beak = np.linalg.norm((p - vec(0, -0.50, -0.170)) / vec(0.115, 0.3, 0.095), axis=1)
    length = length * smoothstep(1.0, 1.6, beak)
    return dict(
        color=color, comb=comb, length=length, wild=0.11 - 0.05 * bridge, clump=0.40 + 0.2 * edge + 0.4 * crown - 0.36 * bridge,
        lift=mix(42, 28, face) + 14 * edge + 26 * crown + 8 * brow - 16 * bridge, settle=mix(15, 9, face) + 10 * edge + 34 * crown - 7 * bridge,
    )


def beak_surface(p):
    q = both(p)
    d = ellipsoid(q, (0, -0.455, -0.165), (0.112, 0.090, 0.078))
    d = join(d, ellipsoid(q, (0, -0.520, -0.160), (0.052, 0.062, 0.062)), 0.05)
    return join(d, ellipsoid(q, (0, -0.558, -0.195), (0.024, 0.024, 0.032)), 0.04)


def beak_line(u):
    a = np.abs(u)
    return -0.186 - 0.026 * np.exp(-((a / 0.26) ** 2)) - 0.012 * np.sin(np.pi * a) + 0.058 * a**2


def tuft_surface(p):
    q = p * vec(1, 1.7, 1)
    d = capsule(q, (0, 0, -0.03), (0.03, 0.01, 0.10), 0.125, 0.085)
    return 0.6 * join(d, capsule(q, (0.03, 0.01, 0.10), (0.095, 0.03, 0.23), 0.080, 0.020), 0.05)


def tuft_style(p, n):
    s = np.clip(p[:, 2] / 0.25, 0, 1)
    inner = smoothstep(0.0, -0.03, p[:, 1]) * blob(p, (0.02, 0, 0.07), (0.055, 0.2, 0.10), 0.35)
    color = mix(mix(PLUM, DUSK, smoothstep(0.4, 0.9, s)), IVORY, 0.9 * inner)
    return dict(color=color, comb=np.tile(vec(0.30, 0.02, 1), (len(p), 1)), length=0.070 + 0.06 * s,
                lift=24.0, settle=6.0, clump=0.75, wild=0.08)


# --- body -------------------------------------------------------------------


def torso_surface(p):
    d = ellipsoid(p, (0, 0.02, 0.35), (0.375, 0.335, 0.27))
    d = join(d, ellipsoid(p, (0, 0.03, 0.58), (0.32, 0.28, 0.23)), 0.18)
    return join(d, ellipsoid(p, (0, 0.33, 0.20), (0.13, 0.15, 0.05), rot("x", -28)), 0.10)


def chevrons(p):
    """Soft feather marks in staggered rows on the breast."""
    row = np.floor(p[:, 2] / 0.108)
    x = (p[:, 0] / 0.155 + 0.5 * (row % 2)) % 1.0 - 0.5
    z = (p[:, 2] / 0.108) % 1.0 - 0.42
    arch = np.abs(z - 1.5 * x * x + 0.12)
    return (1 - smoothstep(0.12, 0.22, arch)) * (1 - smoothstep(0.22, 0.34, np.abs(x)))


def torso_style(p, n):
    q = both(p)
    breast = blob(q, (0, -0.32, 0.38), (0.285, 0.36, 0.36), 0.12)
    marks = chevrons(p) * breast * smoothstep(0.52, 0.42, p[:, 2])
    color = mix(mix(PLUM, DUSK, 0.4 * smoothstep(0.5, 0.15, p[:, 2])), IVORY, breast)
    color = mix(color, mix(PLUM, ROSE, 0.35), marks)
    comb = vec(0, 0, -1) + p * vec(0.4, 0, 0)
    fluff = smoothstep(0.50, 0.62, p[:, 2]) * breast
    return dict(color=color, comb=comb, length=0.066 - 0.022 * breast + 0.035 * fluff, lift=36.0, settle=12.0, clump=0.35)


# Flight feathers: place along the arm (1 is the wrist), root (x, y, z) from there, size when folded
# and spread, angle when folded and spread. Positive x and angles point away from the body.
FEATHERS = (
    (1.0, (-0.040, 0.020, 0.040), 0.88, 1.02, -4, -24),
    (1.0, (-0.018, 0.008, 0.020), 1.00, 1.18, -1, 4),
    (1.0, (0.008, -0.004, 0.025), 0.98, 1.20, 3, 31),
    (1.0, (0.030, -0.016, 0.050), 0.86, 1.12, 7, 57),
    (0.86, (0.034, -0.026, 0.040), 0.55, 1.00, 8, 84),
)


def wing_surface(p):
    d = ellipsoid(p, (0, 0, -0.13), (0.122, 0.066, 0.185))
    return join(d, ellipsoid(p, (0, 0, -0.27), (0.092, 0.050, 0.075)), 0.06)


def feather_surface(p):
    """A broad vane with a rounded tip, thin like a leaf."""
    q = p * vec(1, 3.0, 1)
    return 0.6 * join(capsule(q, (0, 0, 0), (0, 0, -0.11), 0.034, 0.062), ellipsoid(q, (0, 0, -0.165), (0.070, 0.055, 0.085)), 0.04)


def feather_style(p, n):
    s = np.clip(-p[:, 2] / 0.25, 0, 1)
    side = np.abs(p[:, 0]) / mix(0.036, 0.070, smoothstep(0.0, 0.6, s))
    rim = np.maximum(smoothstep(0.70, 0.98, side), smoothstep(0.86, 0.97, s))
    shaft = (1 - smoothstep(0.003, 0.008, np.abs(p[:, 0]))) * smoothstep(0.9, 0.7, s)
    under = smoothstep(-0.1, 0.4, n[:, 1])  # the side that faces you when a wing is raised
    color = mix(mix(PLUM, DUSK, 0.75), PLUM, smoothstep(0.35, 0.95, s))
    color = mix(color, mix(PLUM, ROSE, 0.45 * s), under)
    color = mix(mix(color, ROSE, 0.5 * shaft), ROSE, 0.9 * rim)
    comb = np.stack([np.sign(p[:, 0]) * 0.55 * (1 - shaft), 0 * s, 0 * s - 1], 1)
    return dict(color=color, comb=comb, length=0.026 + 0.012 * s, lift=14.0, settle=2.0, clump=0.25, wild=0.05)


def wing_style(p, n):
    s = -p[:, 2]
    row = (s - 0.040 * np.abs(np.cos(np.pi * p[:, 0] / 0.088)) - 0.02) / 0.105
    edge = np.where((row > 0) & (row < 3), row % 1.0, 0) ** 2.5
    color = mix(mix(PLUM, DUSK, smoothstep(0.10, 0.35, s)), ROSE, 0.85 * edge)
    return dict(color=color, comb=np.tile(vec(0, 0, -1), (len(p), 1)), length=mix(0.065, 0.045, smoothstep(0.1, 0.3, s)),
                lift=26.0, settle=6.0, clump=0.45, wild=0.08)


def leg_surface(p):
    return capsule(p, (0, 0, 0.03), (0, 0, -0.13), 0.125, 0.085)


def leg_style(p, n):
    return dict(color=np.tile(IVORY, (len(p), 1)), comb=np.tile(vec(0, 0, -1), (len(p), 1)), length=0.065, lift=34.0,
                settle=12.0, clump=0.5)


def foot_surface(p):
    d = ellipsoid(p, (0, -0.02, -0.235), (0.060, 0.070, 0.050))
    for x, y in ((-0.088, -0.120), (0.0, -0.165), (0.088, -0.120)):
        d = join(d, capsule(p, (x * 0.35, -0.03, -0.245), (x, y, -0.262), 0.036, 0.037), 0.022)
    return d


def lid_color(off, sign):
    """Ivory like the face, with a breath of rose along the upper lash line."""
    return mix(IVORY, ROSE, (0.85 if sign > 0 else 0.25) * smoothstep(48, 2, off))


class Owl(Character):
    name = "owl"
    hip = 0.145
    shoulder = (0.300, -0.02, 0.60)
    arm_rest = 0.46
    arm_length = 0.40
    wrist, palm_at = 0.27, 0.38
    bones = (0.25, 0.25)
    twist_zone = (-1.0, -0.5)  # a flat wing turns as a whole
    toe = 0.55
    round = 0.42
    size = 1.05
    sit_drop, sit_legs = 0.062, (0, 6)
    lash_color = INK * 0.6
    lip_color = rgb("#7a3216")
    rim_color = DUSK * 0.5
    lid_skin = lid_skin_shut = mix(IVORY, ROSE, 0.5) * 0.8
    blush_color = rgb("#ff7a62")
    blush_spot = ((0.360, -0.36, -0.20), (0.088, 0.24, 0.080))
    pad_color = CORAL
    lid_hairs = 9000
    param_defaults = {"mouth_smile": 0.6}
    ear_base, ear_lean, ear_swivel = (0.330, -0.03, 0.345), 34, -10
    ear_marks = ((0, 0, 0.0), (0.115, 0.03, 0.31))  # root and tip
    chin, hat_level, sole_at = (0, -0.34, -0.33), 0.47, (0, -0.08, -0.297)
    face = dict(
        corner=((0.105, -0.50, -0.150), (0.055, 0.2, 0.050)), cheek=((0.27, -0.40, -0.25), (0.14, 0.22, 0.09)),
        inner=((0.15, -0.40, 0.31), (0.09, 0.2, 0.09)), outer=((0.33, -0.36, 0.30), (0.10, 0.2, 0.09)),
    )
    iris = dict(
        iris=61, pupil=0.56, glow=0.18, dark=rgb("#07323c"), light=rgb("#1f9c98"), spark=rgb("#8ff0cf"),
        rim=rgb("#06161c"), black=rgb("#020508"), white=rgb("#efe6ea"), corner=rgb("#7a5a80"),
    )
    # name: (moves with the head, middle of the wing tip, feathers point to, inner side faces, elbow bends to)
    targets = {
        "mouth": (True, (0.10, -0.62, -0.40), (-0.75, -0.1, 0.8), (0.2, 1, 0.2), (0.8, -0.2, -1)),
        "cheek": (True, (0.45, -0.50, -0.33), (0.10, 0, 1), (-0.3, 1, 0), (1, 0, -0.8)),
        "eyes": (True, (0.25, -0.66, 0.00), (-0.40, 0, 1), (0, 1, 0), (1, -0.1, -0.6)),
        "ear": (True, (0.62, -0.12, 0.24), (-0.05, 0, 1), (-0.5, -1, 0), (1, 0, -0.5)),
        "up": (True, (0.63, -0.32, 0.10), (0.18, -0.1, 1), (0, -1, 0), (1, -0.1, -0.8)),
        "wave": (True, (0.64, -0.34, -0.06), (0.45, -0.1, 1), (0, -1, 0), (0.8, -0.1, -1)),
        "side": (True, (0.67, -0.30, -0.24), (1, -0.1, 0.9), (0, -1, 0), (0.3, -0.1, -1)),
        "chest": (False, (0.060, -0.48, 0.53), (-0.10, -0.2, 1), (-1, 0.5, 0), (1, -0.1, -0.8)),
        "belly": (False, (0.10, -0.44, 0.36), (-1, -0.2, -0.45), (0, 1, 0.2), (1, 0.1, 0)),
    }

    def __init__(self):
        fur = dict(length=0.28, color=lambda lam, off, sign, shut: lid_color(off, sign))
        lash = dict(upper=0.0125, lower=0.0045, flicks=((44, 18, 0.20), (58, 20, 0.24)))
        self.eye_pair = [
            Eye(side, vec(*EYE["center"]) * vec(side, 1, 1), EYE["radii"], EYE["outward"], EYE["up"], 52, -52, fur, lash)
            for side in (1, -1)
        ]
        self.mouth = Mouth(beak_surface, MOUTH, beak_line, 0.120, soft=0.20)

    def build_rest(self):
        head = self.grow(head_surface, mesh_from(head_surface, (-0.75, -0.75, -0.5), (0.75, 0.65, 0.65), 0.018), head_style, 230_000, 1, 0.045)
        head["hair_low"] = self.mouth.below(head["points"][:, 0])
        head["low"] = self.mouth.below(head["verts"])
        beak = self.mouth.split(*mesh_from(beak_surface, (-0.16, -0.65, -0.29), (0.16, -0.33, -0.05), 0.008))

        def limb(surface, low, high, style, count, seed, locks=0.045):
            return self.grow(surface, mesh_from(surface, low, high, 0.014), style, count, seed, locks)

        return dict(
            head=head,
            beak=dict(zip(("verts", "quads", "low"), beak)),
            torso=limb(torso_surface, (-0.48, -0.42, 0.0), (0.48, 0.55, 0.9), torso_style, 120_000, 2),
            arm=limb(wing_surface, (-0.2, -0.12, -0.42), (0.2, 0.12, 0.12), wing_style, 45_000, 3, 0.035),
            feather=self.grow(
                feather_surface, mesh_from(feather_surface, (-0.09, -0.04, -0.27), (0.09, 0.04, 0.05), 0.007), feather_style, 12_000, 8, 0.02
            ),
            leg=limb(leg_surface, (-0.2, -0.2, -0.26), (0.2, 0.2, 0.2), leg_style, 24_000, 4),
            sole=dict(zip(("verts", "quads"), mesh_from(foot_surface, (-0.16, -0.24, -0.33), (0.16, 0.08, -0.16), 0.010))),
            ear=limb(tuft_surface, (-0.18, -0.15, -0.18), (0.22, 0.15, 0.32), tuft_style, 26_000, 5, 0.035),
        )

    def hand(self, bend, side, tag):
        """Flight feathers: tucked in while the wing hangs, a fan when it is raised."""
        spread, big = self.p[f"arm_{tag}_spread"], self.p[f"arm_{tag}_big"]
        for i, (at, root, *size, folded, fanned) in enumerate(FEATHERS):
            turn = rot("x", 3 * i - 6) @ rot("y", -side * mix(folded, fanned, spread))
            m = bend.frame(at) @ affine(turn * mix(*size, spread) * (1 + big), vec(*root) * vec(side, 1, 1))
            self.place("feather", lambda x, m=m: apply(m, x), f"feather-{tag}{i}", mirror=side < 0)

    def features(self, top, bottom):
        d = self.parts["beak"]
        shine = stage.skin_material("beak", CORAL, rough=0.32, soft=0.45, specular=0.5, coat=0.2)
        self.solid("beak", (self.warp(d["verts"], d["low"]), d["quads"]), shine)


if __name__ == "__main__":
    main(Owl())
