"""Cut the letters for the dial out of the Inter variable font.

    uv run --with fonttools --with freetype-py python studio/fonts.py Inter-Variable.ttf

Writes firmware/src/fonts.h. Every size gets its own weight, because small letters on a small screen
need a little more ink than large ones.
"""

import io
import sys
from pathlib import Path

import freetype
from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import instantiateVariableFont

OUT = Path(__file__).resolve().parents[1] / "firmware/src/fonts.h"
SIZES = {16: (600, 14), 19: (500, 14), 24: (500, 28), 30: (600, 32)}  # Pixels: weight, optical size.
CODES = [
    *range(0x20, 0x7F), *range(0xA0, 0x180), *range(0x218, 0x21C), 0x2013, 0x2014,
    *range(0x2018, 0x201F), 0x2022, 0x2026, 0x20AC, *range(0x2190, 0x2194),
]
CLOSE = {*range(0x21, 0x7F), *map(ord, "ÄÖÜäöüß„“”’éèàç")}  # Only these are moved closer together.


def pairs(font, names):
    """The kerning of all pairs of these letters, in font units."""
    found = {}
    table = font["GPOS"].table
    wanted = {i for f in table.FeatureList.FeatureRecord if f.FeatureTag == "kern" for i in f.Feature.LookupListIndex}
    for index in sorted(wanted):
        lookup = table.LookupList.Lookup[index]
        here = {}
        for sub in lookup.SubTable:
            if sub.LookupType == 9:
                sub = sub.ExtSubTable
            if sub.LookupType != 2:
                continue
            covered = [g for g in sub.Coverage.glyphs if g in names]
            if sub.Format == 1:
                for glyph in covered:
                    for record in sub.PairSet[sub.Coverage.glyphs.index(glyph)].PairValueRecord:
                        if record.SecondGlyph in names and record.Value1:
                            here.setdefault((glyph, record.SecondGlyph), getattr(record.Value1, "XAdvance", 0) or 0)
            else:
                first, second = sub.ClassDef1.classDefs, sub.ClassDef2.classDefs
                for a in covered:
                    row = sub.Class1Record[first.get(a, 0)].Class2Record
                    for b in names:
                        value = row[second.get(b, 0)].Value1
                        here.setdefault((a, b), (getattr(value, "XAdvance", 0) or 0) if value else 0)
        for pair, value in here.items():
            found[pair] = found.get(pair, 0) + value
    return found


def cut(source, size, weight, optical):
    font = TTFont(source)
    place = {"wght": weight, "opsz": optical, "slnt": 0}
    axes = {a.axisTag for a in font["fvar"].axes}
    instantiateVariableFont(font, {k: v for k, v in place.items() if k in axes}, inplace=True)
    data = io.BytesIO()
    font.save(data)
    data.seek(0)
    face = freetype.Face(data)
    face.set_pixel_sizes(0, size)
    unit = size / font["head"].unitsPerEm
    names = {name: code for code, name in font.getBestCmap().items() if code in CODES}
    letters, bits = [], bytearray()
    for code in CODES:
        face.load_char(chr(code), freetype.FT_LOAD_RENDER | freetype.FT_LOAD_TARGET_LIGHT)
        glyph, image = face.glyph, face.glyph.bitmap
        letters.append((code, round(glyph.linearHoriAdvance / 4096), image.width, image.rows,
                        glyph.bitmap_left, glyph.bitmap_top, len(bits)))
        for row in range(image.rows):
            line = [min(15, (v + 8) // 17) for v in image.buffer[row * image.pitch :][: image.width]]
            line += [0] * (len(line) % 2)
            bits += bytes(a << 4 | b for a, b in zip(line[::2], line[1::2], strict=True))
    kern = sorted(
        (names[a] << 16 | names[b], round(v * unit * 16))
        for (a, b), v in pairs(font, names).items()
        if {names[a], names[b]} <= CLOSE and abs(v * unit * 16) >= 8
    )
    high = round(size * 1.21) + 1
    return letters, bits, kern, high, round(size * 0.97)


def numbers(values, width=24):
    values = list(map(str, values))
    return ",\n".join(",".join(values[i : i + width]) for i in range(0, len(values), width))


def main():
    out = [
        "#pragma once", '#include "letters.h"',
        "// Inter, (c) 2020 The Inter Project Authors, SIL Open Font License 1.1. Made by studio/fonts.py.",
    ]
    for size, (weight, optical) in SIZES.items():
        letters, bits, kern, high, base = cut(sys.argv[1], size, weight, optical)
        name = f"inter{size}"
        out.append(f"inline constexpr Letter {name}Letters[] = {{")
        out.append(",".join("{%s}" % ",".join(map(str, letter)) for letter in letters) + "};")
        out.append(f"inline constexpr uint8_t {name}Bits[] = {{\n{numbers(bits)}}};")
        out.append(f"inline constexpr uint32_t {name}Pairs[] = {{\n{numbers([k for k, _ in kern])}}};")
        out.append(f"inline constexpr int8_t {name}Shifts[] = {{\n{numbers([v for _, v in kern])}}};")
        out.append(
            f"inline constexpr Font {name}{{{high}, {base}, {len(letters)}, {len(kern)}, "
            f"{name}Letters, {name}Bits, {name}Pairs, {name}Shifts}};"
        )
        print(size, len(letters), "letters", len(bits), "bytes", len(kern), "pairs", file=sys.stderr)
    OUT.write_text("\n".join(out) + "\n")


if __name__ == "__main__":
    main()
