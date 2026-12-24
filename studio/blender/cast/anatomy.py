"""Where things are in the finished cell, measured on the posed figure and not by eye.

All positions are pixels of the 216 x 234 cell, origin top left. "L" and "R" are left and right in
the picture, while the rig counts from the character's own point of view.
"""

import bpy
import numpy as np
from mathutils import Vector

from .geometry import apply, unit, vec
from .stage import CELL, DISTANCE, FOOT, UNIT

FUR = 0.022  # how far the short fur of the skull stands out, in head units


def project(p):
    """World points to cell pixels, the same long lens as the render."""
    p = np.asarray(p, float)
    near = DISTANCE / (DISTANCE + p[..., 1]) * UNIT
    middle = CELL[1] / 2 / UNIT - FOOT / UNIT
    return np.stack([CELL[0] / 2 + p[..., 0] * near, CELL[1] / 2 - (p[..., 2] - middle) * near], -1)


def seen(points, own, count=90):
    """Share of the points that the camera sees. `own` names the objects they belong to."""
    scene, graph = bpy.context.scene, bpy.context.evaluated_depsgraph_get()
    eye = Vector((0, -DISTANCE, CELL[1] / 2 / UNIT - FOOT / UNIT))
    points = points[:: max(1, len(points) // count)]
    hits = 0
    for p in points:
        way = Vector(p.tolist()) - eye
        hit, at, _, _, thing, _ = scene.ray_cast(graph, eye, way.normalized())
        hits += not hit or (at - eye).length > way.length - 0.03 or any(thing.name.startswith(n) for n in own) and (at - eye).length > way.length - 0.2
    return hits / max(len(points), 1)


def spot(p):
    return [round(float(v), 1) for v in p]


def measure(who):
    skin, head = who.skins, who.world @ who.head
    out = {}

    # The skull: an axis from the chin side to the crown, a ring where a hat sits.
    foot, top = project(apply(head, vec([0, 0.03, -0.3], [0, 0.03, 0.5])))
    up = unit(top - foot) if np.linalg.norm(top - foot) > 1 else np.array([0.0, -1.0])
    across = np.array([-up[1], up[0]])
    scale = float(np.linalg.norm(head[:3, 2])) * UNIT
    flat = project(skin["head"])
    height = flat @ up
    weight = np.exp((height - height.max()) / 0.6)
    crown = (flat * weight[:, None]).sum(0) / weight.sum() + up * FUR * scale
    out["crown"], out["up"] = spot(crown), [round(float(v), 3) for v in up]
    rest = who.parts["head"]["verts"]
    ring = rest[np.abs(rest[:, 2] - who.hat_level) < 0.012]
    span = project(apply(head, ring)) @ across
    middle = project(apply(head, vec([0, 0.5 * (ring[:, 1].min() + ring[:, 1].max()), who.hat_level])))[0]
    out["hat"] = spot(middle) + [round(float(np.ptp(span)) + 2 * FUR * scale, 1)]
    out["chin"] = spot(flat[np.argmin(np.linalg.norm(rest - vec(*who.chin), axis=1))])

    for name, tag in (("L", "r"), ("R", "l")):
        ear = skin[f"ear-{tag}"]
        root, tip = project(apply(who.world @ who.ear_matrix[tag], vec(*who.ear_marks) * vec(1 if tag == "l" else -1, 1, 1)))
        along = unit(tip - root)
        side = project(ear) @ np.array([-along[1], along[0]])
        shown = seen(ear, [f"ear-{tag}"]) > 0.15
        out[f"ear{name}"] = {"root": spot(root), "tip": spot(tip), "width": round(float(np.ptp(side)), 1)} if shown else None
    for name, tag in (("L", "r"), ("R", "l")):
        at, points, own = who.grip[tag]
        out[f"hand{name}"] = spot(project(at)) if seen(points, own) > 0.2 else None

    eyes = [(project(p.mean(0)), seen(p, [f"eye-{t}", f"lid-{t}", f"lash-{t}", f"rim-{t}"])) for t, p in ((t, who.eye_front[t]) for t in "rl")]
    out["eyes"] = [spot(p) for p, _ in eyes] if max(s for _, s in eyes) > 0.2 else None
    lips = skin["lips"]
    out["mouth"] = spot(project(who.mouth_middle)) if seen(lips, ["lips", "mouth", "tongue", "head", "beak", "philtrum"]) > 0.15 else None
    out["feet"] = [spot(project(who.sole[t])) for t in "rl"]
    line = getattr(who, "tail", None) if who.p["tail"] > 0 else None
    if line is None:
        out["tail"] = None
    else:
        n = len(line) - 1
        out["tail"] = {k: spot(p) for k, p in zip(("root", "mid", "tip"), project(apply(who.world, line[[0, n // 2, n]])))}
    ahead = unit(head[:3, :3] @ vec(0, -1, 0))
    out["yaw"] = round(float(np.degrees(np.arctan2(ahead[0], -ahead[1]))), 1)
    out["pitch"] = round(float(np.degrees(np.arcsin(np.clip(ahead[2], -1, 1)))), 1)
    return out
