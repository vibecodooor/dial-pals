"""Acting of all 88 poses. Writes poses-panda.json and poses-owl.json beside this file.

Numbers keep their meaning for both characters. Every pose is a small set of changes to the neutral
figure. All poses that share a body with pose 0 change nothing but the head, so nothing below it moves.
"""

import json
import math
from pathlib import Path


def sides(**values):
    """The same value on both sides: arm_x_raise becomes arm_l_raise and arm_r_raise."""
    out = {}
    for name, value in values.items():
        for tag in "lr":
            out[name.replace("_x", f"_{tag}", 1) if "_x" in name else f"{name}_{tag}"] = value
    return out


def hands(place, spread=0.0, tags="lr", **more):
    out = {}
    for tag in tags:
        out |= {f"arm_{tag}_to": place, f"arm_{tag}_reach": 1, f"arm_{tag}_spread": spread}
        out |= {f"arm_{tag}_{k}": v for k, v in more.items()}
    return out


def mirror(pose):
    """The same pose for the other side of the picture."""
    out = {}
    for name, value in pose.items():
        parts = [{"l": "r", "r": "l"}.get(part, part) for part in name.split("_")]
        flip = name in ("head_yaw", "head_tilt", "gaze_x", "body_yaw", "body_lean", "hips", "tail_side", "tail_sway")
        out["_".join(parts)] = -value if flip else value
    return out


def run(phase):
    """One moment of the run to the right. phase 0 puts the near foot in front, 0.5 the far one."""
    a = 2 * math.pi * phase
    stride, high = math.cos(a), 0.5 - 0.5 * math.cos(2 * a - math.pi / 2)  # lowest just after a foot lands
    lift = {"r": max(0.0, -math.sin(a)), "l": max(0.0, math.sin(a))}
    pose = {
        "body_yaw": 62 + 4 * stride, "head_yaw": -13 - 4 * stride, "body_bend": 13, "head_pitch": 5 - 5 * high, "head_tilt": 1.5 * stride,
        "hop": 0.044 + 0.062 * high, "squash": 0.045 - 0.075 * high, "crouch": 0.12 * (1 - high),
        "mouth_open": 0.30 + 0.14 * high, "mouth_smile": 0.95, "cheek": 0.3, **sides(brow=0.25),
        **sides(ear=-0.45 + 0.55 * (0.5 - 0.5 * math.cos(2 * a - math.pi))),
        "tail_side": 0, "tail_sway": 0.22 * math.sin(a), "tail_curl": 0.5 - 0.9 * high,
    }
    for tag, s in (("r", stride), ("l", -stride)):
        pose |= {
            f"leg_{tag}_swing": 60 * s, f"leg_{tag}_lift": 0.75 * lift[tag], f"leg_{tag}_foot": -(26 if s > 0 else 8) * s + 10 * lift[tag],  # the foot behind pushes off flat
            f"arm_{tag}_raise": 36 + 12 * s, f"arm_{tag}_fwd": 14 - 56 * s, f"arm_{tag}_elbow_raise": -8, f"arm_{tag}_elbow_fwd": 34 - 22 * s,
            f"arm_{tag}_spread": 0.35 + 0.15 * s,
        }
    return pose


def sorrow(w, tilt, **more):
    """w is 0 for hardly touched and 1 for the deepest grief."""
    return {
        "crouch": 0.95 * w, "body_bend": 14 * w, "head_pitch": -13 * w, "head_tilt": tilt, "head_in": 0.045 * w, **sides(ear=-0.95 * w),
        "mouth_smile": 0.3 - 1.2 * w, "brow_angle": min(1, 1.25 * w), **sides(brow=0.2 * w), "lid_tilt": 0.8 * w, "pupil": 0.4 * w,
        **sides(arm_x_raise=30 - 16 * w, arm_x_fwd=8 + 14 * w), "tail_drop": 0.9 * w, "tail_curl": -0.3 * w, **more,
    }


def around(k):
    """The head circles: k = 0 looks up, 4 to the right of the picture, 8 down, 12 to the left."""
    a = 2 * math.pi * k / 16
    x, y = math.sin(a), math.cos(a)
    return {
        "head_yaw": 47 * x, "head_pitch": 25 * y if y > 0 else 27 * y, "head_tilt": 7 * x * (0.35 - y), "gaze_x": 0.55 * x, "gaze_y": 0.55 * y,
        **sides(brow=0.35 * max(y, 0) - 0.05), "mouth_smile": 0.45, **sides(ear=0.2 * y),
    }


def poses(who):
    owl = who == "owl"
    smile = 0.65 if owl else 0.45
    rest = {"mouth_smile": smile}
    shut = sides(lid=1)
    laugh = {**shut, "lid_arc": 1, "mouth_smile": 1, "cheek": 0.9, **sides(brow=0.55)}
    half_raised = {"arm_l_raise": 62, "arm_l_fwd": 16, "arm_l_elbow_raise": 26, "arm_l_elbow_fwd": 14, "arm_l_twist": 0 if owl else 60, "arm_l_spread": 0.6}
    out = [
        rest,
        {**rest, **sides(lid=0.5, brow=-0.08)},
        {**rest, **shut, "lid_arc": -0.6, **sides(brow=-0.15)},
        {**rest, "crouch": 0.16, "head_in": 0.006},
        {**rest, "crouch": 0.36, "head_in": 0.014, **sides(lid=0.08)},
        {**rest, "crouch": 0.14, "breath": 0.8, "head_in": 0.0},
    ]
    strides = [run(k / 8) for k in range(8)]
    out += strides + [mirror(p) for p in strides]

    # 22 to 25, the wave
    hello = {"mouth_smile": 1, "cheek": 0.4, **sides(brow=0.45, ear=0.3)}
    out += [
        {**hello, **half_raised, "mouth_open": 0.15, "head_tilt": 2},
        {**hello, **hands("up", 1, "l"), "mouth_open": 0.42, "head_tilt": 4},
        {**hello, **hands("wave", 1, "l"), "mouth_open": 0.50, "head_tilt": 10},
        {**hello, **half_raised, "arm_l_raise": 48, "arm_l_elbow_raise": 12, "arm_l_spread": 0.35, "mouth_open": 0.08, "head_tilt": 3},
    ]

    # 26 to 30, the jump for joy
    joy = {"mouth_smile": 1, "cheek": 0.6, **sides(brow=0.6), "tail_curl": -0.3}
    out += [
        {**joy, "crouch": 0.75, "head_in": 0.02, "head_pitch": 5, "gaze_y": 0.35, "mouth_open": 0.2, **sides(ear=-0.2, arm_x_raise=34, arm_x_fwd=-34, arm_x_spread=0.3)},
        {**joy, **hands("up", 1), "hop": 0.05, "squash": -0.045, "mouth_open": 0.75, "head_pitch": 4, **sides(ear=0.1, leg_x_foot=-14)},
        {**joy, **laugh, **hands("up", 1, z=0.04), "hop": 0.24, "squash": -0.02, "mouth_open": 1, "head_pitch": 6,
         **sides(ear=-0.25, leg_x_out=26, leg_x_swing=26, leg_x_lift=0.15)},
        {**joy, **hands("side", 1), "hop": 0.06, "squash": -0.02, "mouth_open": 0.8, **sides(ear=0.7, leg_x_out=12), "tail_curl": -0.6},
        {**joy, "crouch": 0.55, "squash": 0.03, "head_in": 0.02, "mouth_open": 0.4, **sides(ear=-0.35, arm_x_raise=62, arm_x_elbow_raise=14, arm_x_fwd=16, arm_x_spread=0.6)},
    ]

    # 31 to 38, sorrow: looks away while sinking, looks up at the lowest point
    out += [
        sorrow(0.10, 0),
        sorrow(0.34, 2, gaze_y=-0.15),
        sorrow(0.62, 8, gaze_y=-0.45, gaze_x=0.15, **sides(lid=0.22)),
        sorrow(0.86, 11, gaze_y=-0.7, gaze_x=0.2, **sides(lid=0.42)),
        sorrow(1.0, 3, crouch=0.70, head_in=0.065, gaze_y=0.55, **sides(lid=0.12), pupil=0.9, **hands("belly")),
        sorrow(0.72, -7, gaze_y=-0.3, gaze_x=-0.1, **sides(lid=0.25)),
        sorrow(0.40, -8, gaze_y=0.1, **sides(lid=0.08)),
        sorrow(0.13, -2, mouth_smile=0.3),
    ]

    # 39 to 44, asking: only the head changes
    ask = {**hands("chest"), "brow_angle": 0.65, **sides(brow=0.3, ear=-0.15), "pupil": 0.8, "mouth_smile": 0.25, "gaze_y": 0.15, "crouch": 0.1}
    out += [
        ask,
        {**ask, "head_tilt": -7, "gaze_x": 0.05},
        {**ask, "head_tilt": 8, "brow_angle": 0.85, "mouth_smile": 0.1},
        {**ask, "head_tilt": -3, "head_pitch": 5, "gaze_y": 0.45, "brow_angle": 0.9, **sides(ear=-0.4)},
        {**ask, "head_tilt": -9, "mouth_open": 0.25, "mouth_smile": 0.45, **sides(brow=0.45, ear=0.1)},
        {**ask, "mouth_smile": 0.7, "brow_angle": 0.4, "cheek": 0.4, **sides(ear=0.2)},
    ]

    # 45 to 50, thinking with a hand at the chin
    think = {**hands("mouth", 0.25, "r"), "head_tilt": -8, "head_yaw": 5, "mouth_smile": 0.05}
    out += [
        {**think, "gaze_x": 0.45, "gaze_y": 0.6, "brow_l": 0.7, "brow_r": 0.1, "ear_l": 0.3},
        {**think, "gaze_x": 0.6, "gaze_y": 0.8, "brow_l": 0.95, "brow_r": 0.0, "ear_l": 0.4, "ear_r": -0.2, "head_tilt": -10},
        {**think, "gaze_x": 0.1, "gaze_y": 0.85, "brow_l": 0.6, "brow_r": 0.5, "mouth_smile": -0.1, "head_pitch": 4},
        {**think, "gaze_x": -0.45, "gaze_y": 0.6, "brow_l": 0.2, "brow_r": 0.8, "mouth_wide": -0.3, "head_tilt": -6, "ear_r": 0.3},
        {**think, "gaze_x": 0.1, "gaze_y": -0.2, "brow_angle": -0.45, **sides(lid=0.32), "mouth_smile": -0.15, "mouth_wide": -0.3, "head_tilt": -7},
        {**think, "gaze_y": 0.1, **sides(lid=-0.2, brow=0.75, ear=0.6), "mouth_smile": 0.9, "mouth_open": 0.18, "cheek": 0.3, "head_tilt": -6},
    ]

    # 51 to 56, tilting the head over the body of pose 0
    out += [
        rest,
        {**rest, "head_tilt": 13, "head_yaw": -5, "brow_l": 0.15, "brow_r": 0.45, "ear_l": 0.2, "ear_r": 0.4},
        {**rest, "head_tilt": -13, "head_yaw": 5, "brow_l": 0.45, "brow_r": 0.15, "ear_l": 0.4, "ear_r": 0.2},
        {**rest, "head_tilt": -13, "head_yaw": 5, **shut, "lid_arc": 0.55, "mouth_smile": 0.9, "cheek": 0.5, **sides(brow=0.25)},
        {**rest, "head_pitch": -3, **shut, "lid_arc": 0.55, "mouth_smile": 0.9, "cheek": 0.5, **sides(brow=0.2, ear=-0.1)},
        {**rest, "mouth_smile": smile + 0.2, "cheek": 0.2, **sides(brow=0.12)},
    ]
    out += [around(k) for k in range(16)]  # 57 to 72

    # 73 to 76, speech over the body of pose 0; 77, a softer blink
    out += [
        {**rest, "mouth_open": 0.20, "mouth_smile": 0.5, "cheek": 0.1, **sides(brow=0.08)},
        {**rest, "mouth_open": 0.50, "mouth_smile": 0.65, "cheek": 0.25, **sides(brow=0.18)},
        {**rest, "mouth_open": 0.95, "mouth_smile": 0.75, "cheek": 0.4, **sides(brow=0.38)},
        {**rest, "mouth_open": 0.85 if owl else 0.70, "mouth_smile": 0.1 if owl else -0.3, "mouth_wide": -1, **sides(brow=0.30)},
        {**rest, **sides(lid=0.25, brow=-0.04)},
    ]

    # 78 and 79, night
    asleep = {**shut, "lid_arc": -1, "mouth_smile": 0.5, **sides(brow=-0.2)}
    if owl:
        asleep |= {"fluff": 1, "sit": 0.35, "head_in": 0.335, "head_pitch": -5, "head_tilt": 4, **sides(ear=-0.8, arm_x_raise=40, arm_x_elbow_raise=-46)}
        out += [asleep, {**asleep, "breath": 1, "fluff": 1.14, "head_in": 0.31, "head_pitch": -3, **sides(ear=-0.7)}]
    else:
        asleep |= {"curl": 1, "head_tilt": -12, "head_yaw": 10, "head_pitch": -5, **sides(ear=-0.3), **hands("pillow"), "arm_l_x": -0.12, "arm_r_x": 0.27}
        out += [asleep, {**asleep, "breath": 1, **sides(ear=-0.22)}]

    # 80 and 81, listening
    listen = {**hands("ear", 0.45, "l"), "gaze_x": 0.7, "gaze_y": 0.1, "brow_l": 0.7, "brow_r": 0.35, "mouth_smile": 0.2, "mouth_open": 0.10,
              "ear_l": 0.5, "ear_turn_l": 10, "ear_r": 0.1}
    out += [{**listen, "head_tilt": 9, "head_yaw": -6}, {**listen, "head_tilt": 17, "head_yaw": -11, "gaze_x": 0.8, "brow_l": 1, **sides(lid=-0.15)}]

    # 82 and 83, shy
    shy = {"crouch": 0.35, "head_in": 0.02, "head_pitch": -6, "blush": 0.9, "mouth_smile": 0.85, "cheek": 0.5, **sides(ear=-0.45), "tail_curl": 0.8}
    out += [
        {**shy, **shut, "lid_arc": 0.4, **hands("eyes", 0.4, big=0.40, x=0.04 if owl else 0.02), **sides(brow=0.3)},
        {**shy, **hands("eyes", 0.55, big=0.22, x=0.13, z=-0.10), "head_tilt": 6, "brow_angle": 0.5, **sides(brow=0.45, ear=-0.2), "pupil": 0.5},
    ]

    # 84 and 85, dancing
    dance = {**laugh, **hands("up", 0.8 if owl else 1, "l", z=-0.05 if owl else 0), **{k.replace("_l_", "_r_"): v for k, v in half_raised.items()}, "arm_r_raise": 66, "arm_r_spread": 0.8,
             "hips": 0.6 if owl else 0.9, "body_lean": -9, "head_tilt": 8 if owl else 12, "mouth_open": 0.7, "leg_r_out": 24, "leg_r_lift": 0.35, "leg_r_foot": 12,
             "crouch": 0.1, **sides(ear=0.3), "tail_side": 1, "tail_sway": 0.1}
    out += [dance, mirror(dance)]

    out += [
        # 86, roaring with laughter
        {**laugh, **hands("belly", 0.1), "mouth_open": 1, "cheek": 1, "head_pitch": 17, "head_tilt": -5, "body_bend": -9, "squash": 0.02, **sides(ear=-0.35, brow=0.7)},
        # 87, in love
        {**(hands("cheek", 0.35, x=0.04, z=-0.07) if owl else hands("cheek")), "blush": 1, "pupil": 1.05, "mouth_smile": 0.95, "cheek": 0.35, "brow_angle": 0.35, **sides(brow=0.55, ear=0.35),
         "head_tilt": 7, "gaze_y": 0.12, "tail_curl": 0.7, "hips": 0.3},
    ]
    assert len(out) == 88, len(out)
    return {f"{i:02d}": {k: round(v, 3) if isinstance(v, float) else v for k, v in p.items()} for i, p in enumerate(out)}


if __name__ == "__main__":
    for who in ("panda", "owl"):
        lines = [f'  "{name}": {json.dumps(pose)}' for name, pose in poses(who).items()]
        Path(__file__).with_name(f"poses-{who}.json").write_text("{\n" + ",\n".join(lines) + "\n}\n")
