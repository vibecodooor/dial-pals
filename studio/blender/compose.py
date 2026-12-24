"""Finished pictures from raw renders. Needs Pillow and numpy.

compose.py cell <in.png> <out.png>            final 216 x 234 frame with transparency
compose.py portrait <in.png> <out.png>        1080 x 1080 on a night-blue backdrop
"""

import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

NIGHT = (9, 13, 36)
CELL = (216, 234)


def shrink(image, size):
    """Downsample with premultiplied alpha, so that no dark or bright fringe appears."""
    small = image.convert("RGBa").resize(size, Image.LANCZOS, reducing_gap=3.0)
    return small.convert("RGBA")


def crisp(image, amount=45):
    """A light touch of sharpening inside the figure; the outline stays soft."""
    r, g, b, a = image.split()
    rgb = Image.merge("RGB", (r, g, b)).filter(ImageFilter.UnsharpMask(radius=0.8, percent=amount, threshold=0))
    done = Image.merge("RGBA", (*rgb.split(), a))
    done.info.clear()  # colour profile and notes that Blender adds to its renders
    return done


def cell(path):
    return crisp(shrink(Image.open(path).convert("RGBA"), CELL))


def on(image, color):
    ground = Image.new("RGBA", image.size, (*color, 255))
    ground.alpha_composite(image)
    return ground


def backdrop(size):
    """Night sky: a soft pool of light behind the figure and a darker edge."""
    y, x = np.mgrid[0:size, 0:size].astype(np.float32) / size
    glow = np.exp(-(((x - 0.5) / 0.42) ** 2 + ((y - 0.50) / 0.46) ** 2))[..., None]
    floor = np.exp(-(((x - 0.5) / 0.46) ** 2 + ((y - 0.955) / 0.09) ** 2))[..., None]
    c = np.array(NIGHT, np.float32) * 1.05 + glow * np.array((34, 50, 104), np.float32) + floor * np.array((26, 34, 66), np.float32)
    c += np.random.default_rng(1).uniform(-0.8, 0.8, c.shape)  # hides banding
    return Image.fromarray(np.clip(c, 0, 255).astype(np.uint8), "RGB").convert("RGBA")


def portrait(source, size=1080):
    figure = crisp(shrink(Image.open(source).convert("RGBA"), (size, size)), 25)
    left, _, right, bottom = figure.getchannel("A").point(lambda v: 255 if v > 128 else 0).getbbox()
    scene = backdrop(size)
    shadow = Image.new("L", (size, size), 0)
    middle, half = (left + right) / 2 - size * 0.02, (right - left) * 0.36
    ImageDraw.Draw(shadow).ellipse((middle - half, bottom - size * 0.030, middle + half, bottom + size * 0.012), fill=190)
    shadow = shadow.filter(ImageFilter.GaussianBlur(size * 0.012))
    scene.paste(Image.new("RGBA", scene.size, (3, 4, 14, 255)), mask=shadow)
    scene.alpha_composite(figure)
    return scene


def main():
    kind, source, out = sys.argv[1:]
    picture = {"cell": cell, "portrait": lambda path: portrait(path).convert("RGB")}[kind](source)
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    picture.save(out, optimize=True)


if __name__ == "__main__":
    main()
