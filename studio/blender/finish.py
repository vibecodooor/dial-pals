"""From raw renders to the finished pose set. Needs Pillow and numpy.

finish.py poses <raw folder> <who> <out folder>   frames 00.png to 87.png, anatomy.json, <who>.png
finish.py film  <out folder> <who>                <who>.gif from the finished frames
finish.py check <out folder> <who>                numbers that must hold, one line per problem
finish.py props <raw folder> <out folder>         hats, bobbles, helpers and props.json
"""

import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image

from compose import CELL, cell, crisp, on, shrink

SKY = (0x22, 0x30, 0x5C)
SHARED = [0, 1, 2, *range(51, 78)]  # poses that share the body of pose 0
STANDING = [*range(0, 6), *range(22, 27), *range(30, 78), *range(78, 88)]


def frames(folder):
    return [Image.open(folder / f"{i:02d}.png").convert("RGBA") for i in range(88)]


def solid_rows(image):
    return np.where((np.asarray(image)[..., 3] > 127).any(1))[0]


def contact_sheet(pictures, columns=12):
    w, h = CELL
    board = Image.new("RGB", (columns * w, -(-len(pictures) // columns) * h), SKY)
    for i, p in enumerate(pictures):
        board.paste(on(p, SKY).convert("RGB"), (i % columns * w, i // columns * h))
    return board


def poses(raw, who, out):
    raw, folder = Path(raw), Path(out) / who
    folder.mkdir(parents=True, exist_ok=True)
    numbers = json.loads((raw / f"{who}.json").read_text())
    done, anatomy = [], []
    for i in range(88):
        picture = cell(raw / who / f"{i:02d}.png")
        picture.save(folder / f"{i:02d}.png", optimize=True)
        done.append(picture)
        anatomy.append({**numbers[f"{i:02d}"], "ground": int(solid_rows(picture)[-1])})
    lines = ",\n".join(json.dumps(a) for a in anatomy)
    (folder / "anatomy.json").write_text(f"[\n{lines}\n]\n")
    contact_sheet(done).save(Path(out) / f"{who}.png", optimize=True)


# --- film -------------------------------------------------------------------

FPS = 20


def script():
    """The scenes of the film as a list of (pose, ticks of 50 ms)."""
    rest = [(0, 14)]
    blink = [(77, 1), (1, 1), (2, 2), (1, 1), (77, 1), (0, 8)]
    run_right = [(6 + k % 8, 2) for k in range(24)]
    run_left = [(14 + k % 8, 2) for k in range(24)]
    wave = [(22, 3), *[(23, 4), (24, 4)] * 4, (23, 3), (25, 3), (0, 6)]
    joy = [(26, 4), (27, 2), (28, 5), (29, 2), (30, 3)] * 3 + [(0, 8)]
    sorrow = [(31, 4), (32, 4), (33, 5), (34, 7), (35, 24), (36, 5), (37, 4), (38, 4), (0, 6)]
    look = [(57 + k, 3) for k in range(16)] + [(57, 3), (0, 6)]
    talk = [(p, 2) for p in (73, 74, 75, 74, 73, 76, 74, 73, 0, 73, 75, 76, 73, 74, 75, 74, 56, 56, 73, 74, 76, 73)]
    return rest + blink + run_right + run_left + rest[:1] + wave + joy + sorrow + look + blink + talk + rest + blink


def film(out, who):
    out = Path(out)
    pictures = [on(p, SKY).convert("RGB") for p in frames(out / who)]
    scenes = script()
    # One palette for the whole film, taken from the contact sheet, so that no colour flickers.
    small = contact_sheet([p.convert("RGBA") for p in pictures]).resize((1296, 936), Image.LANCZOS)
    palette = small.quantize(255, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE)
    ready = [p.quantize(palette=palette, dither=Image.Dither.NONE) for p in pictures]
    reel = [ready[i] for i, _ in scenes]
    reel[0].save(
        out / f"{who}.gif", save_all=True, append_images=reel[1:], duration=[t * 1000 // FPS for _, t in scenes], loop=0, optimize=False, disposal=1
    )
    seconds = sum(t for _, t in scenes) / FPS
    print(f"{who}.gif: {seconds:.1f} s, {(out / f'{who}.gif').stat().st_size / 1e6:.1f} MB")


# --- check ------------------------------------------------------------------


def check(out, who):
    folder = Path(out) / who
    pictures, anatomy = frames(folder), json.loads((folder / "anatomy.json").read_text())
    assert len(anatomy) == 88
    problems = 0

    def report(i, text):
        nonlocal problems
        problems += 1
        print(f"{who} {i:02d}: {text}")

    base = np.asarray(pictures[0]).astype(int)
    worst = (0, 0)
    for i, (p, a) in enumerate(zip(pictures, anatomy)):
        alpha = np.asarray(p)[..., 3]
        if p.size != CELL:
            report(i, f"size {p.size}")
        edge = max(alpha[0].max(), alpha[-1].max(), alpha[:, 0].max(), alpha[:, -1].max())
        if edge:
            report(i, f"touches the edge, alpha {edge}")
        if i in STANDING and a["ground"] != 225:
            report(i, f"stands on row {a['ground']}")
        if i in SHARED:
            low = slice(200, 234)  # legs and lower body, out of reach of the head and its shadow
            shift = int(np.abs(np.asarray(p)[low, :, 3].astype(int) - base[low, :, 3]).max())
            worst = max(worst, (shift, i))
    print(f"{who}: {problems} problems; outline of the shared body differs by at most {worst[0]} of 255 (pose {worst[1]:02d})")


def props(raw, out):
    raw, out = Path(raw), Path(out)
    out.mkdir(parents=True, exist_ok=True)
    facts = json.loads((raw / "props.json").read_text())
    for name, fact in facts.items():
        picture = crisp(shrink(Image.open(raw / f"{name}.png").convert("RGBA"), tuple(fact["size"])))
        picture.save(out / f"{name}.png", optimize=True)
        alpha = np.asarray(picture)[..., 3]
        edge = max(alpha[0].max(), alpha[-1].max(), alpha[:, 0].max(), alpha[:, -1].max())
        if edge > 40 and name not in ("snowball", "goldball"):
            print(f"{name}: touches the edge, alpha {edge}")
    lines = ",\n".join(f'  "{k}": {json.dumps(v)}' for k, v in facts.items())
    (out / "props.json").write_text("{\n" + lines + "\n}\n")


if __name__ == "__main__":
    {"poses": poses, "film": film, "check": check, "props": props}[sys.argv[1]](*sys.argv[2:])
