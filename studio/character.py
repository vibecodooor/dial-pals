"""Turns a folder of pictures and measured points into everything the packer needs.

A recipe names the character and its folder. The folder holds 00.png to 87.png and anatomy.json, and
the props folder holds the wardrobe with props.json. studio/README.md explains both.
"""

import json
import math

import numpy as np
from pack import FACES_LEFT, FREE_ARMS, ITEMS, PROFILE
from PIL import Image

STAGE = 192, 208  # The packed drawings may be finer than this, the measurements are not.
RESTING = {*range(6), *range(51, 58), *range(73, 78)}  # Arms hang, so breathing may move them.
TURNED = 40  # Degrees. From here on he counts as seen from the side.


def short(value, low=-127, high=127):
    return int(min(high, max(low, round(value))))


def measure(index, points, scale):
    """One drawing's row of the table that the rig reads. See Anatomy in firmware/src/cast.h."""

    def at(name, part=None):
        value = points.get(name)
        value = value and value[part] if part else value
        return value and [v / scale for v in value]

    crown, up, chin, hat = at("crown"), points["up"], at("chin"), at("hat")
    feet = np.mean(points["feet"], 0) / scale
    ears = []
    for name in ("earL", "earR"):
        root, tip = at(name, "root"), at(name, "tip")
        ears.append((*root, tip[0] - root[0], tip[1] - root[1], points[name]["width"] / scale / 2) if root else (0,) * 5)
    left, right = ears
    root, tip, tail = at("tail", "root"), at("tail", "tip"), (0, 0, 0, 0)
    if root and index in RESTING:
        # The part behind the body stays where it is. It starts to swing next to the arm.
        side = "handR" if tip[0] > feet[0] else "handL"
        hand = at(side) or root
        x = hand[0] + (4 if side == "handR" else -4)
        tail = x, root[1], tip[0] - x, tip[1] - root[1]
    yaw = points["yaw"]
    flags = (index in RESTING) * FREE_ARMS | (abs(yaw) >= TURNED) * PROFILE | (yaw <= 25) * FACES_LEFT
    lean = math.degrees(math.atan2(up[0], -up[1]))
    row = [crown[1], crown[0], chin[1], feet[1], feet[0]]
    for part in range(5):
        row += [left[part], right[part]]
    row += [hat[0], hat[1], lean, *tail]
    signed = {9, 10, 11, 12, 17, 20, 21}
    return (*(short(v) if i in signed else short(v, 0, 255) for i, v in enumerate(row)), flags)


def touch(points, scale):
    """Where a finger finds him while he stands still, in pixels of the screen."""

    def screen(p):
        return p[0] / scale * 1.125 + 71.5, p[1] / scale * 1.125 + 38.8

    crown, chin = screen(points["crown"]), screen(points["chin"])
    hat = points["hat"][2] / scale * 1.125
    tips = [screen(points[e]["tip"]) for e in ("earL", "earR") if points[e]]
    roots = [screen(points[e]["root"]) for e in ("earL", "earR") if points[e]]
    top = min([crown[1], *(y for _, y in tips)])
    ears = (round(top - 26), round(max(y for _, y in roots) - 4), round(min(abs(x - 180) for x, _ in roots) - 6),
            round(max(abs(x - 180) for x, _ in tips) + 30)) if tips else (0, -1, 0, 0)
    return (180, round((crown[1] + chin[1]) / 2), round(hat * 0.62 + 6), round((chin[1] - crown[1]) / 2 + 8), *ears, round(chin[1] + 4), 278, 66)


def load(recipe, folder):
    pictures, props = folder / recipe["pictures"], folder / recipe["props"]
    frames = [np.asarray(Image.open(pictures / f"{i:02}.png").convert("RGBA")) for i in range(recipe.get("poses", 88))]
    points = json.loads((pictures / "anatomy.json").read_text())
    if len(points) != len(frames) or any(f.shape != frames[0].shape for f in frames):
        raise SystemExit("Every drawing needs the same size and one entry in anatomy.json")
    height, width = frames[0].shape[:2]
    scale = width / STAGE[0]
    if round(height / scale) != STAGE[1]:
        raise SystemExit("Drawings must be 192 x 208 or a multiple of it, such as 216 x 234")
    table = json.loads((props / "props.json").read_text())
    items = {}
    for key, name in zip(ITEMS, [*ITEMS[:5], *recipe["helpers"]], strict=True):
        pin = table[name]["anchor"]
        bobble = np.subtract(table[name].get("tip", pin), pin)  # From the brim to the tip of the hat.
        items[key] = Image.open(props / f"{name}.png"), [round(v) for v in pin], [round(v) for v in bobble]
    hands = [p for p in (points[0]["handL"], points[0]["handR"]) if p]
    hand = np.abs(np.array(hands) - [width / 2, 0]).mean(0) / scale
    chin = points[0]["chin"][1] / scale
    row = frames[0][round((points[0].get("mouth") or points[0]["chin"])[1]), : width // 2, 3]
    empty = np.flatnonzero(row < 128)  # Beside his left cheek. A tail may hide the right one.
    return dict(
        id=recipe["id"], name=recipe["name"], frames=frames, items=items, detail=scale, ears=recipe["ears"],
        anatomy=[measure(i, p, scale) for i, p in enumerate(points)], touch=touch(points[0], scale),
        cheek=short((width / 2 - empty[-1]) / scale) if len(empty) else 0,
        arms=(short(chin - 4, 0, 255), short(hand[1] + 12, 0, 255), short(hand[0] - 17, 0, 255)),
    )
