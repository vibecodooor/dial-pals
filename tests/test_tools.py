import io
import json
import shlex
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "preview"), str(ROOT / "studio"), str(ROOT / "bridge")]
import dial
import numpy as np
import pack
import preview
import voice_setup
from PIL import Image

BLANK = bytes(preview.PICTURE)


class CommandTests(unittest.TestCase):
    def test_build_accepts_a_name_or_file(self):
        ringo = ROOT / "cast/ringo.cast"
        with tempfile.TemporaryDirectory() as folder, patch.object(dial, "BUILD", Path(folder)), patch.object(dial, "run"):
            for cast in ("ringo", str(ringo)):
                dial.build(cast)
                self.assertEqual((Path(folder) / "built-in.cast").read_bytes(), ringo.read_bytes())

    def test_shots_accepts_names_and_reports_a_bad_file_once(self):
        with tempfile.TemporaryDirectory() as folder:
            script, target = Path(folder) / "script", Path(folder) / "sheet.png"
            script.write_text("wait 100\nshot\n")
            args = [sys.executable, ROOT / "dial.py", "shots"]
            done = subprocess.run([*args, "ringo,olive", script, target, "1"], capture_output=True)
            self.assertEqual(done.returncode, 0, done.stderr)
            with Image.open(target) as sheet:
                sheet.verify()
            bad = Path(folder) / "bad.cast"
            bad.write_bytes(b"bad")
            for name in (bad, "missing"):
                done = subprocess.run([*args, name, script, target], capture_output=True, text=True)
                self.assertNotEqual(done.returncode, 0)
                self.assertEqual(len(done.stderr.splitlines()), 1, done.stderr)
                self.assertIn(Path(name).stem, done.stderr)

    def test_pack_names_the_missing_step(self):
        with tempfile.TemporaryDirectory() as folder:
            recipe = Path(folder) / "ringo.json"
            recipe.write_text(json.dumps({"pictures": "missing", "props": "props"}))
            done = subprocess.run([sys.executable, ROOT / "studio/pack.py", recipe, Path(folder) / "out.cast"],
                                  capture_output=True, text=True)
            self.assertNotEqual(done.returncode, 0)
            self.assertEqual(len(done.stderr.splitlines()), 1, done.stderr)
            self.assertIn("dial.py draw", done.stderr)

    def test_cast_names_leave_a_spare_byte(self):
        image = Image.new("RGBA", (1, 1), "white")
        items = {key: (image, (0, 0), (0, 0)) for key in pack.ITEMS}
        data = dict(frames=[np.asarray(image)], anatomy=[], items=items, arms=(0, 0, 0),
                    touch=(0,) * 11, ears="none", detail=1)
        block = pack.build(id="a" * 11, name="ü" * 9 + "a", **data)
        self.assertEqual((block[19], block[39]), (0, 0))
        for key, name in (("x" * 12, "Ok"), ("ok", "ü" * 10), ("a\0b", "Ok")):
            with self.subTest(key=key, name=name), self.assertRaises(ValueError):
                pack.build(id=key, name=name, **data)


class VoiceSetupTests(unittest.TestCase):
    def test_bad_downloads_and_bad_copies_are_refused(self):
        with tempfile.TemporaryDirectory() as folder:
            for name, (url, digest) in voice_setup.FILES.items():
                with self.subTest(name=name):
                    path = Path(folder) / name
                    with patch("builtins.print"), patch("urllib.request.urlopen", return_value=io.BytesIO(b"wrong")):
                        with self.assertRaises(SystemExit):
                            voice_setup.fetch(url, path, digest)
                    self.assertFalse(path.exists())
                    path.write_bytes(b"wrong")
                    with self.assertRaises(SystemExit):
                        voice_setup.fetch(url, path, digest)

    def test_an_unexpected_archive_is_not_unpacked(self):
        data = io.BytesIO()
        with zipfile.ZipFile(data, "w") as archive:
            archive.writestr("source/src/test.py", "wrong")
        with tempfile.TemporaryDirectory() as folder:
            for url in voice_setup.SOURCES:
                with patch("urllib.request.urlopen", return_value=io.BytesIO(data.getvalue())):
                    with self.assertRaises(SystemExit):
                        voice_setup.unpack(url, Path(folder))
                self.assertFalse((Path(folder) / "test.py").exists())


class DataAreaTests(unittest.TestCase):
    """The characters as they lie on the board, read by the same code as on the board."""

    def test_everyone_moves_in(self):
        dial.BUILD.mkdir(exist_ok=True)
        app = preview.Dial([str(dial.host()), str(dial.collect(dial.everyone()))])
        self.addCleanup(app.app.communicate)
        seen = set()
        for name in dial.everyone():
            app.step([f"A1 CAST {name}"], "33 0 0 0 0")
            for _ in range(120):  # One leaves, the other one comes.
                _, picture = app.step(["A1 idle 0 0 Pal"], "33 0 0 0 0")
            self.assertNotEqual(picture, BLANK)
            seen.add(picture)
        self.assertEqual(len(seen), len(dial.everyone()))

    def test_a_damaged_area_is_refused(self):
        area = bytearray(dial.collect(dial.everyone()).read_bytes())
        with tempfile.TemporaryDirectory() as folder:
            for cut in (16, 80, 100_000):
                path = Path(folder) / "casts.bin"
                path.write_bytes(area[:cut] + b"\xff" * (cut == 100_000) * (len(area) - cut))  # As after an interrupted flash.
                done = subprocess.run([dial.host(), path], capture_output=True, input=b"", check=False)
                self.assertEqual((done.returncode, done.stdout), (1, b""))


class HookSettingsTests(unittest.TestCase):
    def test_a_hook_outlives_the_python_that_printed_it(self):
        with patch.object(sys, "executable", "/gone/venv/bin/python"):
            hook = json.loads(dial.hooks("codex"))["hooks"]["Stop"][0]["hooks"][0]
        self.assertEqual(shlex.split(hook["command"])[0], "python3")

    def test_every_event_calls_the_hook(self):
        for agent, events in dial.EVENTS.items():
            found = json.loads(dial.hooks(agent))["hooks"]
            self.assertEqual(list(found), events.split())
            for (group,) in found.values():
                (hook,) = group["hooks"]
                self.assertIn(f"bridge/hook.py {agent}", hook["command"])

    def test_a_project_that_is_gone_never_stops_an_agent(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(dial, "ROOT", Path(folder) / "gone"):
            hook = json.loads(dial.hooks("claude"))["hooks"]["Stop"][0]["hooks"][0]
        done = subprocess.run(hook["command"], shell=True, input=b"{}", capture_output=True, check=False)
        self.assertEqual((done.returncode, done.stdout), (0, b""))


if __name__ == "__main__":
    unittest.main()
