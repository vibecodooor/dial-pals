"""Shared skeleton: turns one flat set of parameters into a posed character."""

import hashlib
import json
from pathlib import Path

import numpy as np

from . import groom, stage
from .deform import Bend, arc, bending, elbow, ray, rounded
from .face import ball
from .geometry import affine, apply, blob, both, gradient, mix, rgb, rot, smoothstep, unit, vec

HERE = Path(__file__).resolve().parent.parent

# Sides are the character's own: "l" is on the right of the picture.
DEFAULTS = {
    # Head, degrees. Positive yaw looks towards the right of the picture, positive pitch looks up,
    # positive tilt drops the right side of the picture. head_in pulls the head into the shoulders.
    "head_yaw": 0.0, "head_pitch": 0.0, "head_tilt": 0.0, "head_in": 0.0,
    # Face. lid: 0 open, 1 closed, below 0 wide awake. lid_lift raises the lower lid.
    # lid_arc bends the closed line: -1 asleep, 1 laughing. brow_angle: -1 stern, 1 worried.
    "lid_l": 0.0, "lid_r": 0.0, "lid_lift": 0.0, "lid_arc": -0.5, "lid_tilt": 0.0,
    "brow_l": 0.0, "brow_r": 0.0, "brow_angle": 0.0, "gaze_x": 0.0, "gaze_y": 0.0, "pupil": 0.0,
    "mouth_open": 0.0, "mouth_smile": 0.35, "mouth_wide": 0.0, "cheek": 0.0, "blush": 0.0,
    # Ears or ear tufts: 1 perked, -1 folded down. ear_turn swivels them, degrees.
    "ear_l": 0.0, "ear_r": 0.0, "ear_turn_l": 0.0, "ear_turn_r": 0.0,
    # Arms or wings, degrees. raise lifts sideways, fwd lifts to the front; elbow_* is added below
    # the elbow. *_to names a target, *_reach blends towards it, *_x/y/z shift it (x away from the
    # middle), *_big enlarges the hand. *_spread fans the flight feathers of the owl.
    "arm_l_raise": 30.0, "arm_l_fwd": 8.0, "arm_l_elbow_raise": -14.0, "arm_l_elbow_fwd": 14.0, "arm_l_twist": 0.0,
    "arm_r_raise": 30.0, "arm_r_fwd": 8.0, "arm_r_elbow_raise": -14.0, "arm_r_elbow_fwd": 14.0, "arm_r_twist": 0.0,
    "arm_l_to": "", "arm_l_reach": 0.0, "arm_l_x": 0.0, "arm_l_y": 0.0, "arm_l_z": 0.0, "arm_l_big": 0.0, "arm_l_spread": 0.0,
    "arm_r_to": "", "arm_r_reach": 0.0, "arm_r_x": 0.0, "arm_r_y": 0.0, "arm_r_z": 0.0, "arm_r_big": 0.0, "arm_r_spread": 0.0,
    # Legs. swing forward and out sideways in degrees, lift 0..1 pulls the foot up, foot pitches it.
    "leg_l_swing": 0.0, "leg_l_out": 0.0, "leg_l_lift": 0.0, "leg_l_foot": 0.0,
    "leg_r_swing": 0.0, "leg_r_out": 0.0, "leg_r_lift": 0.0, "leg_r_foot": 0.0,
    # Body. hips shifts the weight to one side while the feet stay.
    "hips": 0.0,
    "body_yaw": 0.0, "body_lean": 0.0, "body_bend": 0.0, "crouch": 0.0, "sit": 0.0,
    "hop": 0.0, "squash": 0.0, "breath": 0.0,
    # Night. curl lies the panda down around its tail, fluff puffs up the plumage of the owl.
    "curl": 0.0, "fluff": 0.0,
    # Tail (red panda only). tail 0 hides it, tail_side 1..-1 moves it from one side to the other,
    # tail_drop lets it sink to the ground.
    "tail": 1.0, "tail_side": 1.0, "tail_sway": 0.0, "tail_curl": 0.0, "tail_drop": 0.0,
}

HIP, NECK = 0.24, 0.70
LEG = 0.20  # hip to ankle as modelled; the leg is squeezed to fit
HAIR = ("points", "color", "thick")


class Character:
    """Subclasses provide rest parts, face hardware and colours."""

    name = ""
    head_center = 0.41  # above the neck
    head_scale = 1.12
    hip = 0.17
    ankle = 0.10
    shoulder = (0.235, 0.0, 0.59)
    arm_rest = 0.44  # as modelled
    arm_length = 0.38  # hanging
    wrist = 0.30  # the hand beyond this point never stretches
    palm_at = 0.36  # middle of the hand
    round = 0.52  # how much narrower the mouth gets for an O
    bones = (0.27, 0.27)  # upper arm and forearm when the hand goes to a target
    twist_zone = (0.25, 0.95)  # part of the arm that turns with the palm
    fur_radius = 0.0025
    size = 1.0
    sit_drop, sit_legs = 0.045, (78, 26)  # sinking of the hips; legs forward and out
    param_defaults = {}
    glints = ((-0.34, 0.40, 9.5, 13.0, 1.0), (0.27, -0.36, 3.5, 6.5, 0.55), (-0.05, 0.60, 5.0, 40.0, 0.10))

    # --- rest pose ---

    def rest(self):
        """Dictionary of rest parts. Growing them takes seconds, so they are cached on disk."""
        digest = hashlib.sha256()
        for f in ("cast/geometry.py", "cast/groom.py", "cast/face.py", f"{self.name}.py"):
            digest.update((HERE / f).read_bytes())
        cache = HERE / ".cache" / f"{self.name}-{digest.hexdigest()[:12]}.npz"
        if cache.exists():
            parts = {}
            with np.load(cache) as z:
                for key in z.files:
                    part, field = key.split("/")
                    parts.setdefault(part, {})[field] = z[key]
            return parts
        parts = self.build_rest()
        cache.parent.mkdir(exist_ok=True)
        for old in cache.parent.glob(f"{self.name}-*.npz"):
            old.unlink()
        np.savez(cache, **{f"{p}/{k}": v for p, d in parts.items() for k, v in d.items()})
        return parts

    def build_rest(self):
        raise NotImplementedError

    @staticmethod
    def grow(surface, mesh, style, count, seed, locks=0.05):
        """Mesh plus combed hair as one flat rest part."""
        verts, quads = mesh
        skin = np.asarray(style(verts, gradient(surface, verts))["color"], np.float32) * 0.62
        return dict(verts=verts, quads=quads, skin=skin, **groom.comb(surface, mesh, style, count, seed, locks))

    # --- posing ---

    def pose(self, params, density=1.0, clay=False):
        p = {**DEFAULTS, **self.param_defaults, **params}
        unknown = set(p) - set(DEFAULTS)
        if unknown:
            raise SystemExit(f"unknown parameters: {', '.join(sorted(unknown))}")
        self.p, self.density, self.clay = p, density, clay
        if not hasattr(self, "parts"):
            self.parts = self.rest()
        self.fur = stage.fur_material()
        self.skin = stage.skin_material("skin", rough=0.8, specular=0.1)
        self.pad = stage.skin_material("pad", self.pad_color, rough=0.5, soft=0.5, specular=0.3)

        self.skins, self.grip, self.sole, self.ear_matrix, self.eye_front = {}, {}, {}, {}, {}
        self.skeleton()
        self.place("torso", self.breathe)
        for side, tag in ((1, "l"), (-1, "r")):
            self.arm(side, tag)
            self.leg(side, tag)
        self.build_head()
        self.extras()

    def skeleton(self):
        """Matrices of the whole figure, the spine and the head."""
        p = self.p
        flat = p["squash"]
        wide = 1 / np.sqrt(1 - flat)
        self.world = np.diag(vec(wide * self.size, wide * self.size, (1 - flat) * self.size, 1)) @ affine(rot("z", p["body_yaw"]), (0, 0, p["hop"]))

        drop = 0.075 * p["crouch"] + self.sit_drop * p["sit"]
        # A stride lifts the hips, so that the legs show below the belly.
        stride = min(max(abs(p["leg_l_swing"]), abs(p["leg_r_swing"])) / 50, 1)
        self.pelvis = vec(0.09 * p["hips"], 0.02 * p["crouch"], HIP - drop + 0.07 * stride)
        top = unit(vec(np.tan(np.radians(p["body_lean"])), -np.tan(np.radians(p["body_bend"])), 1))
        length = (NECK - HIP) * (1 - 0.16 * p["crouch"])
        spine = arc(self.pelvis, unit(vec(0, 0, 2) + top), top, length)
        self.torso = Bend(spine, vec(1, 0, 0), (0, 0, HIP), (0, 0, 1), NECK - HIP)

        neck = self.torso.frame(1.0)[:3, 3]
        lean = affine(rot("y", p["body_lean"] * 0.4) @ rot("x", p["body_bend"] * 0.3), neck)
        turn = rot("z", p["head_yaw"]) @ rot("x", -p["head_pitch"]) @ rot("y", p["head_tilt"])
        self.head = lean @ affine(turn) @ affine(np.eye(3) * self.head_scale, (0, 0, self.head_center - p["head_in"]))

    def breathe(self, x):
        swell = 1 + 0.05 * self.p["breath"] * np.exp(-(((x[..., 2] - 0.50) / 0.2) ** 2)) + 0.16 * self.p["fluff"]
        return self.torso(x * np.stack([swell, swell, np.ones_like(swell)], -1))

    def place(self, part, move, label=None, mirror=False):
        """Move a rest part into the world and hand it to the stage."""
        d, label = self.parts[part], label or part
        flip = vec(-1 if mirror else 1, 1, 1)
        quads = d["quads"][:, ::-1] if mirror else d["quads"]
        self.skins[label] = apply(self.world, move(d["verts"] * flip))
        stage.add_mesh(label, self.skins[label], quads, self.skin, d["skin"])
        self.add_hair(label, {k: d[k] for k in HAIR}, lambda x: apply(self.world, move(x * flip)))

    def add_hair(self, label, hair, move):
        if self.clay:
            return
        hair = groom.thin(hair, self.density)
        if self.p["fluff"]:
            roots = hair["points"][:, :1]
            hair["points"] = roots + (hair["points"] - roots) * (1 + 0.5 * self.p["fluff"])
        shape = hair["points"].shape
        hair["points"] = move(hair["points"].reshape(-1, 3)).reshape(shape)
        stage.add_fur(f"{label}-fur", hair, self.fur, self.fur_radius / np.sqrt(self.density))

    def in_head(self, x):
        return apply(self.world @ self.head, x)

    def solid(self, name, mesh, material, color=None):
        """Mesh without hair, given in head space."""
        self.skins[name] = self.in_head(mesh[0])
        stage.add_mesh(name, self.skins[name], mesh[1], material, color)

    # --- limbs ---

    def target(self, name, side, shift):
        """Place of a hand in body space: middle of the hand, finger, palm and elbow directions."""
        in_head, at, *ways = self.targets[name]
        flip = vec(side, 1, 1)
        spot = ((vec(*at) + vec(*shift)) * flip)[None]
        if in_head is None:  # a place on the ground
            return spot[0], *(unit(vec(*w) * flip) for w in ways)
        frame = self.head if in_head else self.torso.frame(1.0)
        turn = frame[:3, :3] / np.linalg.norm(frame[:3, 0])
        at = (apply(self.head, spot) if in_head else self.torso(spot))[0]
        return at, *(unit(turn @ (vec(*w) * flip)) for w in ways)

    def arm(self, side, tag):
        def get(key):
            return self.p[f"arm_{tag}_{key}"]

        root = self.torso((vec(*self.shoulder) * vec(side, 1, 1))[None])[0]
        first = ray(get("raise"), get("fwd"), side)
        last = ray(get("raise") + get("elbow_raise"), get("fwd") + get("elbow_fwd"), side)
        curve = arc(root, first, last, self.arm_length, self.wrist / self.arm_rest)
        twist = np.linspace(0, 1, len(curve)) * get("twist") * side
        tip = self.arm_length / self.arm_rest
        if get("to") and get("reach"):
            at, point, palm, pole = self.target(get("to"), side, (get("x"), get("y"), get("z")))
            goal = at - point * (self.palm_at - self.wrist) * tip
            # The shoulder follows a hand that goes far away.
            way = goal - root
            far = np.linalg.norm(way)
            root = root + way / far * min(0.35 * max(far - 0.42, 0), 0.09)
            joint = elbow(root, goal - point * 0.05, *self.bones, pole)
            bent = rounded([root, joint, goal - point * 0.05, goal], 0.10, len(curve))
            probe = Bend(bent, vec(1, 0, 0), (0, 0, 0), (0, 0, -1), self.wrist)
            turn = np.degrees(np.arctan2(-palm @ probe.x[-1], palm @ probe.y[-1]))
            turned = turn * smoothstep(*self.twist_zone, np.linspace(0, 1, len(curve)))
            w = np.float32(get("reach"))
            curve, twist = mix(curve, bent, w), mix(twist, turned + get("twist") * side, w)
        big = 1 + get("big") * smoothstep(0.4, 1.0, np.linspace(0, 1, len(curve)))
        girth = big * (1 + 0.12 * bending(curve))
        bend = Bend(curve, vec(1, 0, 0), (0, 0, 0), (0, 0, -1), self.wrist, twist, girth, tip * big[-1])
        self.place("arm", bend, f"arm-{tag}", mirror=side < 0)
        self.hand(bend, side, tag)
        middle = apply(self.world, bend(vec([0, 0, -self.palm_at])))[0]
        far = self.parts["arm"]["verts"][:, 2] < -self.wrist
        points = [self.skins[f"arm-{tag}"][far]] + [v for k, v in self.skins.items() if k.startswith(f"feather-{tag}")]
        self.grip[tag] = middle, np.concatenate(points), [f"arm-{tag}", f"feather-{tag}", "palm"]

    def hand(self, bend, side, tag):
        """What sits on the arm: bare pads or feathers."""
        self.pads("palm", bend, side)

    def leg(self, side, tag):
        def get(key):
            return self.p[f"leg_{tag}_{key}"]

        swing, out = get("swing") + self.sit_legs[0] * self.p["sit"], get("out") + self.sit_legs[1] * self.p["sit"]
        if self.p["curl"]:
            return self.tucked_leg(side, tag)
        hip = self.pelvis + vec(self.hip * side, 0, 0)
        # Short legs stretch with the swing, otherwise the feet would stay under the body.
        long = max(self.pelvis[2], HIP) - self.ankle
        long *= 1 + 0.45 * min(abs(get("swing")) / 50, 1)
        ankle = hip + rot("x", -swing) @ rot("y", -out * side) @ vec(0, 0, -long * (1 - 0.55 * get("lift")))
        ankle[0] -= self.pelvis[0]
        ankle[2] = max(ankle[2], self.ankle)
        curve = (hip + np.linspace(0, 1, 13)[:, None] * (ankle - hip)).astype(np.float32)
        bend = Bend(curve, vec(1, 0, 0), (0, 0, 0), (0, 0, -1), LEG)
        sole = affine(rot("z", out * 0.8 * side) @ rot("x", -swing - get("foot")), ankle)

        def move(x):
            w = np.clip((-x[:, 2] / LEG - 0.45) / 0.55, 0, 1)
            return mix(bend(x), apply(sole, x + vec(0, 0, LEG)), w * w * (3 - 2 * w)).astype(np.float32)

        self.place("leg", move, f"leg-{tag}", mirror=side < 0)
        self.pads("sole", move, side)
        self.sole[tag] = apply(self.world, move(vec(self.sole_at) * vec(side, 1, 1)))[0]

    def tucked_leg(self, side, tag):
        """Legs of a character that lies down."""

    def pads(self, part, move, side):
        """Bare skin on hands and feet, if the character has any."""
        if part in self.parts:
            d = self.parts[part]
            verts = apply(self.world, move(d["verts"] * vec(side, 1, 1)))
            quads = d["quads"] if side > 0 else d["quads"][:, ::-1]
            stage.add_mesh(f"{part}-{side}", verts, quads, self.pad)

    # --- head ---

    def warp(self, x, low):
        """Face expression as a smooth offset of rest points. `low` marks the lower jaw."""
        p = self.p
        smile, angle = p["mouth_smile"], p["brow_angle"]
        out = self.mouth.part(x, low, p["mouth_open"], p["mouth_wide"])
        for side, tag in ((1, "l"), (-1, "r")):
            area = {}
            for name, (center, reach_) in self.face.items():
                q = (x - vec(*center) * vec(side, 1, 1)) / vec(*reach_)
                area[name] = np.exp(-(q * q).sum(1))[:, None]
            lift = p[f"brow_{tag}"]
            wide = side * (0.022 * smile + 0.020 * max(p["mouth_wide"], 0))
            out += area["corner"] * vec(wide, 0.01 * smile, 0.040 * smile)
            out += area["cheek"] * vec(side * 0.012, -0.03, 0.045) * (0.3 * max(smile, 0) + 0.7 * p["cheek"])
            out += area["inner"] * vec(side * 0.02 * min(angle, 0), 0, 0.065 * lift + 0.085 * angle)
            out += area["outer"] * vec(0, 0, 0.065 * lift - 0.055 * angle)
        if p["mouth_wide"] < 0:
            q = (x - self.mouth.rest[len(self.mouth.rest) // 2]) / vec(0.19, 0.25, 0.14)
            out[:, 0] += x[:, 0] * self.round * p["mouth_wide"] * np.exp(-(q * q).sum(1))
        return x + out

    def build_head(self):
        p, d = self.p, self.parts["head"]
        tint, skin = (
            mix(c, self.blush_color * f, p["blush"] * self.blushing(x)) for c, x, f in ((d["color"], d["points"][:, 0], 1), (d["skin"], d["verts"], 0.62))
        )
        self.solid("head", (self.warp(d["verts"], d["low"]), d["quads"]), self.skin, skin)
        n, k = d["points"].shape[:2]
        points = self.warp(d["points"].reshape(-1, 3), np.repeat(d["hair_low"], k)).reshape(n, k, 3)
        self.add_hair("head", {**{f: d[f] for f in HAIR}, "points": points, "color": tint}, self.in_head)
        self.eyes()

        lips, bag, top, bottom = self.mouth.build(self.warp, p["mouth_open"], 0.0105)
        self.solid("lips", lips, stage.skin_material("lip", self.lip_color, rough=0.5, specular=0.3))
        self.solid("mouth", bag, stage.skin_material("mouth", rgb("#5a1016"), rough=0.5, soft=0.2, glow=0.06))
        self.mouth_middle = self.in_head((top + bottom)[None] / 2)[0]
        gap = float(top[2] - bottom[2])
        if gap > 0.03:
            tongue = ball(bottom + vec(0, 0.095, 0.16 * gap), (0.55 * self.mouth.w, 0.07, 0.34 * gap), 32)
            self.solid("tongue", tongue, stage.skin_material("tongue", rgb("#f0787a"), rough=0.35, soft=0.4, glow=0.08))
        self.features(top, bottom)

        for side, tag in ((1, "l"), (-1, "r")):
            up, down = max(p[f"ear_{tag}"], 0), max(-p[f"ear_{tag}"], 0)
            turn = rot("y", side * (self.ear_lean - 14 * up + 62 * down)) @ rot("x", 14 * down - 8)
            turn = turn @ rot("z", side * (p[f"ear_turn_{tag}"] + self.ear_swivel))
            m = self.head @ affine(turn, vec(*self.ear_base) * vec(side, 1, 1))
            self.ear_matrix[tag] = m
            self.place("ear", lambda x, m=m: apply(m, x), f"ear-{tag}", mirror=side < 0)

    def blushing(self, x):
        """Where the cheeks glow, 0 to 1."""
        center, radii = self.blush_spot
        return blob(both(x), center, radii, 0.75)

    def features(self, top, bottom):
        """Nose or beak. Gets the middle of the upper and the lower lip."""

    def extras(self):
        """Parts that only one character has."""

    def eyes(self):
        """Eyeballs, lids and lashes."""
        p = self.p
        dark = stage.skin_material("lash", self.lash_color, rough=0.45, specular=0.3)
        soft = stage.skin_material("rim", self.rim_color, rough=0.6, specular=0.2)
        look = {**self.iris, "pupil": self.iris["pupil"] * (1 + 0.35 * p["pupil"])}
        tilt = p["lid_tilt"] + 0.5 * max(p["brow_angle"], 0) + 0.7 * min(p["brow_angle"], 0)
        for eye, tag, seed in zip(self.eye_pair, "lr", (11, 12)):
            eye.close(p[f"lid_{tag}"])
            gaze = eye.gaze(p["gaze_x"], p["gaze_y"], self.toe)
            spots = eye.glints(self.glints, self.world @ self.head, gaze)
            iris = stage.eye_material(f"iris-{tag}", gaze, look, spots)
            stage.add_mesh(f"eye-{tag}", *ball(), iris, matrix=self.world @ self.head @ eye.matrix)
            lam, eps = np.meshgrid(np.linspace(-40, 40, 7), np.linspace(-35, 35, 7))
            self.eye_front[tag] = self.in_head(eye._at(lam.ravel(), eps.ravel(), np.full(49, 1.08)))
            edges = eye.edges(p[f"lid_{tag}"], p["lid_lift"], p["lid_arc"], tilt)
            skin, upper, lower, hair = eye.lids(edges, self.lid_hairs, seed)
            self.solid(f"lid-{tag}", skin, self.skin, np.tile(mix(self.lid_skin, self.lid_skin_shut, eye.shade), (len(skin[0]), 1)))
            self.solid(f"lash-{tag}", upper, dark)
            self.solid(f"rim-{tag}", lower, soft)
            self.add_hair(f"lid-{tag}", hair, self.in_head)


def pose_list(source):
    """Accepts a JSON file or a JSON string: one pose, or a dictionary of named poses."""
    text = source if source.lstrip().startswith("{") else Path(source).read_text()
    data = json.loads(text)
    nested = data and all(isinstance(v, dict) for v in data.values())
    return data if nested else {"pose": data}
