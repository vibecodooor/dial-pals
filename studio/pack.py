"""Pack the drawings of a character into one small file that the dial can read directly.

    python3 dial.py pack ringo

The JSON names the character and says where its pictures are. See studio/README.md. The layout of the
file is described in firmware/src/cast.h.
"""

import json
import struct
import sys
from pathlib import Path

import numpy as np
from PIL import Image

HEADER = "<4sI12s20sHHHBB4B12h4I"
ANATOMY = "<5B4B4b2B2Bb2B2bB"
ENTRY = "<HHhhhhI"
EARS = {"none": 0, "hanging": 1, "upright": 2}
ITEMS = ("santa", "nightcap", "party", "snowball", "goldball", "helperA", "helperB", "helperC")
FREE_ARMS, PROFILE, FACES_LEFT = 1, 2, 4
UNSEEN = {51: 52, 56: 55}  # Drawings no act uses. Their neighbour stands in and saves the room.
SOLID = 32
WEIGHT = np.array([1.0, 1.35, 0.8])  # The eye sees green best.


def rgb565(colour):
    c = np.clip(np.round(np.asarray(colour, float) * [31 / 255, 63 / 255, 31 / 255]), 0, [31, 63, 31]).astype(int)
    return c[..., 0] << 11 | c[..., 1] << 5 | c[..., 2]


def nearest(colours, palette):
    """The closest entry of the palette for every colour."""
    out = np.empty(len(colours), np.uint8)
    b = palette * WEIGHT
    for at in range(0, len(colours), 40_000):
        a = colours[at : at + 40_000] * WEIGHT
        out[at : at + 40_000] = np.argmin((a * a).sum(1)[:, None] - 2 * a @ b.T + (b * b).sum(1), 1)
    return out


def make_palette(frames):
    """256 colours for all drawings together. Rare colours, like the light in an eye, count for more."""
    seen = np.concatenate([f[f[..., 3] > 12][:, :3] for f in frames])
    coarse = (seen >> 2).astype(np.uint32)
    keys, count = np.unique(coarse[:, 0] << 12 | coarse[:, 1] << 6 | coarse[:, 2], return_counts=True)
    colours = np.stack([keys >> 12, keys >> 6 & 63, keys & 63], 1) * 4.0 + 1.5
    weight = np.sqrt(count)
    some = np.random.default_rng(1).choice(len(colours), 250_000, p=weight / weight.sum())
    strip = Image.fromarray(colours[some].astype(np.uint8).reshape(500, 500, 3))
    start = strip.quantize(256, Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE).getpalette()
    palette = np.array(start, float).reshape(-1, 3)
    palette = np.concatenate([palette, np.zeros((256 - len(palette), 3))])
    for _ in range(14):
        near = nearest(colours, palette)
        total = np.bincount(near, weight, 256)
        for c in range(3):
            mean = np.bincount(near, weight * colours[:, c], 256)
            palette[:, c] = np.where(total > 0, mean / np.maximum(total, 1e-9), palette[:, c])
    return palette


def runs(kinds):
    """Neighbours of the same kind, as (kind, start, length)."""
    edges = np.flatnonzero(np.diff(kinds)) + 1
    for start, end in zip([0, *edges], [*edges, len(kinds)], strict=True):
        yield int(kinds[start]), int(start), int(end - start)


def encode(frame, palette):
    """One drawing as rows of runs: nothing, solid colour, or colour with its cover."""
    cover = np.round(frame[..., 3] / 255 * SOLID).astype(int)
    flat = frame[..., :3].reshape(-1, 3).astype(float)
    index = nearest(flat, palette).reshape(cover.shape)
    rows = np.flatnonzero(cover.any(1))
    first, last = rows[0], rows[-1]
    out = bytearray([first, last - first + 1])
    for y in range(first, last + 1):
        kinds = np.where(cover[y] == 0, 0, np.where(cover[y] == SOLID, 1, 2))
        parts = list(runs(kinds))
        if parts[-1][0] == 0:
            parts.pop()
        for kind, start, length in parts:
            while length:
                if kind == 1:
                    size = min(length, 126)
                    out.append(1 << 6 | size if size < 64 else 3 << 6 | (size - 63))
                    out += index[y, start : start + size].tobytes()
                elif kind == 2:
                    size = min(length, 63)
                    out.append(2 << 6 | size)
                    out += np.stack([index[y, start : start + size], cover[y, start : start + size]], 1).astype(np.uint8).tobytes()
                else:
                    size = min(length, 63)
                    out.append(size)
                start, length = start + size, length - size
        out.append(0)
    return bytes(out)


def build(*, id, name, frames, anatomy, items, touch, arms, ears, detail, cheek=0):
    """anatomy: one tuple per drawing in the order of the struct. items: picture, pin and bobble by name."""
    for field, value, limit in (("id", id, 11), ("name", name, 19)):
        if not isinstance(value, str) or not value or "\0" in value or len(value.encode()) > limit:
            raise ValueError(f"{field} must be 1 to {limit} UTF-8 bytes with no null character.")
    palette = make_palette(frames)
    shown = palette.copy()
    block = bytearray(struct.calcsize(HEADER))

    def put(data):
        block.extend(bytes(-len(block) % 4))
        at = len(block)
        block.extend(data)
        return at

    at_palette = put(rgb565(shown).astype("<u2").tobytes())
    at_anatomy = put(b"".join(struct.pack(ANATOMY, *row) for row in anatomy))
    at_drawings = put(bytes(4 * len(frames)))
    at_wardrobe = put(bytes(struct.calcsize(ENTRY) * len(ITEMS)))
    for i, key in enumerate(ITEMS):
        picture, pin, bobble = items[key]
        rgba = np.asarray(picture.convert("RGBA"))
        alpha = np.round(rgba[..., 3] / 255 * 16).astype(np.uint8)
        at = put(rgb565(rgba[..., :3]).astype("<u2").tobytes() + alpha.tobytes())
        entry = struct.pack(ENTRY, picture.width, picture.height, *pin, *bobble, at)
        block[at_wardrobe + i * len(entry) : at_wardrobe + (i + 1) * len(entry)] = entry
    places = [None if i in UNSEEN else put(encode(frame, palette)) for i, frame in enumerate(frames)]
    for i in range(len(frames)):
        struct.pack_into("<I", block, at_drawings + 4 * i, places[UNSEEN.get(i, i)])
    block.extend(bytes(-len(block) % 16))
    height, width = frames[0].shape[:2]
    struct.pack_into(
        *(HEADER, block, 0, b"PAL1", len(block), id.encode(), name.encode(), width, height, round(detail * 256)),
        *(len(frames), EARS[ears], *arms, 0, *touch, cheek, at_palette, at_anatomy, at_drawings, at_wardrobe),
    )
    return bytes(block)


def main():
    recipe = Path(sys.argv[1])
    from character import load  # The measurements of the studio's own characters.

    data = build(**load(json.loads(recipe.read_text()), recipe.parent))
    Path(sys.argv[2]).write_bytes(data)
    print(sys.argv[2], len(data), "bytes")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit("Use python3 dial.py pack ringo or another character name.")
    try:
        main()
    except FileNotFoundError as error:
        sys.exit(f"Run python3 dial.py draw or supply the missing file {Path(error.filename).name}.")
    except (OSError, KeyError, ValueError, TypeError, IndexError, struct.error) as error:
        sys.exit(f"Cannot pack {Path(sys.argv[1]).name} ({error})")
