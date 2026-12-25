"""Plays a script on the real app and keeps pictures of it, as one sheet or as a film.

    python3 dial.py shots CAST[,CAST] SCRIPT OUT.png [columns]
    python3 dial.py shots CAST[,CAST] SCRIPT OUT.webp [width]

In the script "wait 500" lets time pass, "touch 180 100 300" holds a finger there, "turn 2" turns the
knob, "host A1 work 1 3 Codex" sets the state and "shot" keeps the picture. After "film" every step
is kept. Everything else goes to the app as it is.
"""

import subprocess
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

HOST = Path(__file__).resolve().parents[1] / "build/host"
SIDE = 360
STEP = 40  # Milliseconds between the pictures of a film.
ROUND = Image.new("L", (SIDE * 2, SIDE * 2), 0)
ImageDraw.Draw(ROUND).ellipse((0, 0, SIDE * 2 - 1, SIDE * 2 - 1), fill=255)
ROUND = ROUND.resize((SIDE, SIDE), Image.Resampling.LANCZOS)


def play(casts, lines, step=33, host="A1 idle 0 0 Codex"):
    """Yields the bytes of a picture for every shot, or for every step after "film"."""
    with subprocess.Popen([HOST, *casts], stdin=subprocess.PIPE, stdout=subprocess.PIPE) as app:

        def tick(x=0, y=0, down=0, clicks=0):
            app.stdin.write(f"{host}\n{step} {x} {y} {down} {clicks}\n".encode())
            app.stdin.flush()
            frame = app.stdout.read(SIDE * SIDE * 2)
            if len(frame) != SIDE * SIDE * 2:
                raise SystemExit(app.wait() or 1)
            return frame

        frame, film = tick(), False
        for line in lines:
            word, *rest = line.split() or ["#"]
            if word in ("wait", "touch"):
                finger = (int(rest[0]), int(rest[1]), 1) if word == "touch" else ()
                for _ in range(max(1, int(rest[-1]) // step)):
                    frame = tick(*finger)
                    if film:
                        yield frame
            elif word == "turn":
                frame = tick(clicks=int(rest[0]))
                if film:
                    yield frame
            elif word == "host":
                host = line[5:]
            elif word == "film":
                film = True
            elif word == "shot":
                yield frame
            elif not word.startswith("#"):
                app.stdin.write(line.encode() + b"\n")


def picture(frame, around=(24, 24, 28)):
    c = np.frombuffer(frame, "<u2").reshape(SIDE, SIDE).astype(np.uint32)
    rgb = np.stack([(c >> 11) * 255 // 31, (c >> 5 & 63) * 255 // 63, (c & 31) * 255 // 31], 2)
    out = Image.new("RGB", (SIDE, SIDE), around)
    out.paste(Image.fromarray(rgb.astype(np.uint8)), (0, 0), ROUND)
    return out


def film(frames, target, side):
    reel = []
    for frame in frames:
        one = picture(frame)
        one.putalpha(ROUND)
        reel.append(one.resize((side, side), Image.Resampling.LANCZOS))
    reel[0].save(target, save_all=True, append_images=reel[1:], duration=STEP, loop=0, quality=72, method=4)


def main():
    casts, script, target = sys.argv[1].split(","), Path(sys.argv[2]).read_text().splitlines(), sys.argv[3]
    if len(sys.argv) > 4 and (not sys.argv[4].isdecimal() or int(sys.argv[4]) < 1):
        sys.exit("Use a positive number for the columns or width.")
    size = int(sys.argv[4]) if len(sys.argv) > 4 else 0
    if target.endswith(".webp"):
        frames = list(play(casts, script, STEP))
        if not frames:
            sys.exit("Add a shot or film to the script to save a picture.")
        return film(frames, target, size or SIDE)
    shots = [picture(frame) for frame in play(casts, script)]
    if not shots:
        sys.exit("Add a shot to the script to save a picture.")
    columns = size or 5
    rows = -(-len(shots) // columns)
    sheet = Image.new("RGB", (columns * (SIDE + 8), rows * (SIDE + 8)), (24, 24, 28))
    for i, shot in enumerate(shots):
        sheet.paste(shot, (i % columns * (SIDE + 8) + 4, i // columns * (SIDE + 8) + 4))
    sheet.save(target)


if __name__ == "__main__":
    try:
        main()
    except BrokenPipeError:
        sys.exit(1)  # The host reports the bad character.
    except FileNotFoundError as error:
        sys.exit(f"Cannot find {error.filename}.")
    except (IndexError, ValueError, OSError) as error:
        sys.exit(f"Cannot take pictures ({error}).")
