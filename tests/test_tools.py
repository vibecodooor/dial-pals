import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "preview")]
import dial
import preview

BLANK = bytes(preview.PICTURE)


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
