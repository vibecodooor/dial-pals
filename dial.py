#!/usr/bin/env python3
"""Build Dial Pals, try it on the computer and put it on the dial."""

import argparse
import json
import os
import shlex
import shutil
import struct
import subprocess
import sys
import zlib
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent
BUILD = ROOT / "build"
OUT = BUILD / "firmware"
BOARD = (
    "esp32:esp32:esp32s3:PSRAM=opi,FlashSize=16M,"
    "PartitionScheme=app3M_fat9M_16MB,USBMode=hwcdc,CDCOnBoot=cdc"
)
INDEX = "https://espressif.github.io/arduino-esp32/package_esp32_index.json"
EVENTS = {  # What bridge/hook.py wants to hear from each agent.
    "claude": "UserPromptSubmit PostToolUse PostToolUseFailure PermissionRequest Stop StopFailure Interrupt "
    "SubagentStart SubagentStop SessionEnd",
    "codex": "UserPromptSubmit PostToolUse PermissionRequest Stop Interrupt SubagentStart SubagentStop SessionEnd",
}
APP, CASTS = 0x10000, 0x610000  # The first program slot, and the data area behind both slots.
ROOM = 0x9E0000


def run(*args, **options):
    subprocess.run([str(a) for a in args], check=True, **options)


def python():
    """A Python of its own with the packages from requirements.txt, made on first use."""
    home, wanted = BUILD / "venv", (ROOT / "requirements.txt").read_bytes() + sys.version.encode()
    exe, stamp = home / ("Scripts/python.exe" if os.name == "nt" else "bin/python"), home / "installed"
    if not stamp.exists() or stamp.read_bytes() != wanted:
        run(sys.executable, "-m", "venv", "--clear", home)
        run(exe, "-m", "pip", "install", "--quiet", "--disable-pip-version-check", "-r", ROOT / "requirements.txt")
        stamp.write_bytes(wanted)
    return exe


def hooks(agent):
    """The part of the agent's settings that makes it report to the dial."""
    # An agent would take an error as a veto. It must work on when this folder is moved or gone.
    command = shlex.join(["python3", str(ROOT / "bridge/hook.py"), agent]) + " || exit 0"
    hook = {"type": "command", "command": command, "timeout": 5}
    return json.dumps({"hooks": {event: [{"hooks": [hook]}] for event in EVENTS[agent].split()}}, indent=2)


def setup():
    run("arduino-cli", "core", "update-index", "--additional-urls", INDEX)
    run("arduino-cli", "core", "install", "esp32:esp32@4.0.0", "--additional-urls", INDEX)
    run("arduino-cli", "lib", "update-index")
    run("arduino-cli", "lib", "install", "GFX Library for Arduino@1.7.0")


def cast_file(name):
    file = Path(name).expanduser() if str(name).endswith(".cast") else ROOT / "cast" / f"{name}.cast"
    if not file.is_file():
        raise SystemExit(f"Cannot find {name} in cast/ or as a .cast file.")
    return file


def build(cast=None):
    """With a cast, that character becomes part of the program and needs no data area."""
    home = Path.home().as_posix()
    flags = f'"-ffile-prefix-map={ROOT.as_posix()}=." "-ffile-prefix-map={home}=~"'
    if cast:
        data = cast_file(cast).read_bytes()
        (BUILD / "built-in.cast").write_bytes(data)  # The number makes sure that a new character is noticed.
        flags += f' -DBUILT_IN_CAST={zlib.crc32(data)}u "-Wa,-I{BUILD.as_posix()}"'
    run(
        *("arduino-cli", "compile", "--fqbn", BOARD, "--build-path", OUT, "--warnings", "default"),
        *("--build-property", "compiler.optimization_flags=-O2"),
        *("--build-property", "compiler.c.extra_flags=" + flags),
        *("--build-property", "compiler.cpp.extra_flags=" + flags + " -mtext-section-literals"),
        ROOT / "firmware",
        env=dict(os.environ, ARDUINO_BUILD_CACHE_PATH=str(BUILD / "cache")),
    )
    return OUT / "firmware.ino.bin"


def collect(names):
    """All characters behind each other in one file for the data area."""
    block = bytearray(16)
    for name in names:
        block += cast_file(name).read_bytes()
        block += bytes(-len(block) % 16)
    if len(block) > ROOM:
        raise SystemExit("Too many characters for the data area.")
    struct.pack_into("<4sI", block, 0, b"PALS", len(block))
    (BUILD / "casts.bin").write_bytes(block)
    return BUILD / "casts.bin"


def esptool(port, *args):
    data = subprocess.check_output(["arduino-cli", "config", "get", "directories.data"], text=True).strip()
    tools = sorted(Path(data).glob("packages/esp32/tools/esptool_py/*/esptool*"))
    if not tools:
        raise SystemExit("Run python3 dial.py setup first.")
    run(tools[-1], "--chip", "esp32s3", "--port", port, "--baud", "460800", *args)


def everyone():
    return sorted(p.stem for p in (ROOT / "cast").glob("*.cast"))


def flash(port, names, provision):
    casts, program = collect(names), build()
    pieces = [hex(APP), program, hex(CASTS), casts]
    if provision:
        core = next(OUT.glob("*.bootloader.bin")), next(OUT.glob("*.partitions.bin"))
        pieces = ["0x0", core[0], "0x8000", core[1], *pieces]
    pieces = ["0xe000", OUT / "boot_app0.bin", *pieces]
    esptool(port, "--after", "watchdog-reset", "write-flash", "--flash-size", "keep", *pieces)


def shots(args):
    if len(args) not in (3, 4):
        raise SystemExit("Use python3 dial.py shots ringo docs/scenes.txt sheet.png [columns].")
    casts = ",".join(str(cast_file(name)) for name in args[0].split(","))
    host()
    run(python(), ROOT / "preview/shots.py", casts, *args[1:])


def draw():
    run("sh", ROOT / "studio/blender/build.sh", env=dict(os.environ, PYTHON=str(python())))


def pack(name):
    recipe = ROOT / "studio/characters" / f"{name}.json"
    if Path(name).name != name or not recipe.is_file():
        raise SystemExit(f"Cannot find a recipe for {name} in studio/characters/.")
    run(python(), ROOT / "studio/pack.py", recipe, ROOT / "cast" / f"{name}.cast")


def backup(port, file):
    """Everything on the board, so that it can go back to the way it was."""
    if Path(file).exists():
        raise SystemExit(f"{file} already exists.")
    esptool(port, "--after", "watchdog-reset", "read-flash", "0", "0x1000000", file)


def restore(port, file):
    if Path(file).stat().st_size != 0x1000000:
        raise SystemExit(f"{file} is not a complete backup.")
    esptool(port, "--after", "watchdog-reset", "write-flash", "--flash-size", "keep", "0", file)


def host():
    """The app for this computer. It is compiled again when its source has changed."""
    out, source = BUILD / "host", ROOT / "preview/host.cpp"
    newest = max(p.stat().st_mtime for p in [source, *(ROOT / "firmware").rglob("*.*")])
    if not out.exists() or out.stat().st_mtime < newest:
        part = BUILD / f"host-{os.getpid()}"
        run(os.environ.get("CXX", "c++"), "-std=c++17", "-O2", "-Wall", "-Wextra", source, "-o", part)
        part.replace(out)  # In one piece, because somebody else may be using it.
    return out


def test():
    """Everything at once, because the tests do not depend on each other."""
    flags = ["-std=c++17", "-O1", "-g", "-Wall", "-Wextra", "-fsanitize=address,undefined"]
    casts = [ROOT / "cast" / f"{name}.cast" for name in everyone()]

    def check(*args):
        done = subprocess.run([str(a) for a in args], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, check=False)
        return done.returncode, done.stdout

    def native(source):
        out = BUILD / source.stem
        code, said = check(os.environ.get("CXX", "c++"), *flags, source, "-o", out)
        return [(code, said)] if code else list(pool.map(lambda cast: check(out, cast), casts))

    with ThreadPoolExecutor(8) as pool, ThreadPoolExecutor(3) as groups:
        native_tests = groups.map(native, sorted((ROOT / "tests").glob("*.cpp")))
        scripts = groups.submit(check, python(), "-m", "unittest", "discover", "-s", ROOT / "tests")
        results = [r for group in native_tests for r in group] + [scripts.result()]
    for _, said in results:
        print(said, end="")
    if any(code for code, _ in results):
        raise SystemExit("Some tests failed.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("setup", help="install the Arduino core and the display library")
    commands.add_parser("ports", help="list connected boards")
    commands.add_parser("test", help="run all tests without a dial")
    preview = commands.add_parser("preview", help="play with the dial in a browser window")
    make = commands.add_parser("build", help="compile the program without touching the dial")
    make.add_argument("--cast", help="build this one character into the program")
    for name, words in (("backup", "save everything that is on the board"), ("restore", "put a backup back")):
        whole = commands.add_parser(name, help=words)
        whole.add_argument("--port", required=True)
        whole.add_argument("file")
    keep = commands.add_parser("shots", help="turn a script into pictures or a film, see preview/shots.py")
    keep.add_argument("args", nargs="+")
    commands.add_parser("draw", help="draw Ringo and Olive with Blender, named by BLENDER if it is not on the path")
    drawn = commands.add_parser("pack", help="turn the drawings of a character into a file for the dial")
    drawn.add_argument("name")
    send = commands.add_parser("flash", help="put the program and the characters on the dial")
    send.add_argument("--port", required=True)
    send.add_argument("--provision", action="store_true", help="also write the bootloader and the flash layout")
    commands.add_parser("bridge", help="connect the dial with the agents on this computer")
    commands.add_parser("voice", help="fetch the voice that reads answers aloud")
    report = commands.add_parser("hooks", help="print the settings that let an agent report to the dial")
    report.add_argument("agent", choices=EVENTS)
    for sub in (preview, send):
        sub.add_argument("--cast", nargs="+", default=everyone(), help="names in cast/ or files")
    args = parser.parse_args()
    BUILD.mkdir(exist_ok=True)
    if args.command == "setup":
        setup()
    elif args.command == "ports":
        run("arduino-cli", "board", "list")
    elif args.command == "build":
        print(build(args.cast))
    elif args.command == "flash":
        flash(args.port, args.cast, args.provision)
    elif args.command == "shots":
        shots(args.args)
    elif args.command == "draw":
        draw()
    elif args.command == "pack":
        pack(args.name)
    elif args.command in ("backup", "restore"):
        {"backup": backup, "restore": restore}[args.command](args.port, args.file)
    elif args.command == "test":
        test()
    elif args.command == "bridge":
        run(python(), "-u", ROOT / "bridge/bridge.py")
    elif args.command == "voice":
        run(python(), ROOT / "bridge/voice_setup.py")
    elif args.command == "hooks":
        print(hooks(args.agent))
    else:
        files = [cast_file(n) for n in args.cast]
        run(sys.executable, ROOT / "preview/preview.py", host(), *files)


if __name__ == "__main__":
    if not shutil.which("arduino-cli") and sys.argv[1:2] in (["setup"], ["build"], ["flash"], ["ports"], ["backup"], ["restore"]):
        sys.exit("Install arduino-cli first: https://arduino.github.io/arduino-cli/")
    try:
        main()
    except KeyboardInterrupt:
        sys.exit(130)
    except subprocess.CalledProcessError as error:
        sys.exit(error.returncode)  # The command already said what went wrong.
    except OSError as error:
        sys.exit(str(error))
