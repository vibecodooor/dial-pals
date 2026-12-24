import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "bridge"))
import config
import hooks
from config import Settings
from source import Reply, SourceError


class HookTests(unittest.TestCase):
    """Runs hook.py the way an agent does and reads the result the way the bridge does."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home = Path(folder.name)
        self.source = hooks.Hooks(Settings(), self.home / "agents")

    def call(self, *args, text=""):
        env = dict(os.environ, DIALPALS_HOME=str(self.home))
        done = subprocess.run(
            [sys.executable, ROOT / "bridge/hook.py", *args], input=text, text=True, capture_output=True, env=env, check=False
        )
        self.assertEqual((done.returncode, done.stdout), (0, ""))  # Agents read what a hook prints.
        return done.stderr

    def event(self, kind, session="s1", agent="claude", **more):
        data = {"hook_event_name": kind, "session_id": session, "cwd": "/work/shop"} | more
        self.assertEqual(self.call(agent, text=json.dumps(data)), "")

    def moods(self, later=0):
        view = self.source.look(time.time() + later)
        return [(s.agent, s.title, s.mood, s.helpers) for s in view.sessions]

    def test_a_chat_from_start_to_end(self):
        self.event("UserPromptSubmit")
        self.assertEqual(self.moods(), [("Claude", "shop", "work", 0)])
        self.event("PermissionRequest")
        self.assertEqual(self.moods(), [("Claude", "shop", "ask", 0)])
        self.event("PostToolUse")
        self.assertEqual(self.moods(), [("Claude", "shop", "work", 0)])
        self.event("Stop", last_assistant_message="All green.")
        self.assertEqual(self.moods(), [("Claude", "shop", "done", 0)])
        self.assertEqual(self.source.look(time.time()).sessions[0].words, "All green.")
        self.assertEqual(self.moods(later=20), [("Claude", "shop", "idle", 0)])
        self.assertEqual(self.moods(later=20000), [])
        self.event("SessionEnd")
        self.assertEqual(self.moods(), [])

    def test_questions_come_first_then_work(self):
        self.event("Stop", "old")
        self.event("UserPromptSubmit", "busy", "codex")
        self.event("PermissionRequest", "asks")
        self.assertEqual([m[:1] + m[2:3] for m in self.moods()], [("Claude", "ask"), ("Codex", "work"), ("Claude", "done")])

    def test_helpers_belong_to_their_chat(self):
        self.event("UserPromptSubmit")
        self.event("SubagentStart", agent_id="h1", agent_type="Explore")
        self.event("SubagentStart", agent_id="h2", agent_type="Plan")
        self.event("PostToolUse", agent_id="h1")  # Work of a helper does not touch the chat.
        self.event("SubagentStop", agent_id="h2")
        view = self.source.look(time.time())
        self.assertEqual([(h.title, h.parent) for h in view.helpers], [("Explore", "s1")])
        self.assertEqual(self.moods(), [("Claude", "shop", "work", 1)])
        self.event("SessionEnd")
        self.assertEqual(list((self.home / "agents").glob("*.json")), [])

    def test_any_other_program(self):
        self.call("set", "Backup", "work", "Photos", "2026")
        self.assertEqual(self.moods(), [("Backup", "Photos 2026", "work", 0)])
        self.call("set", "Backup", "gone")
        self.assertEqual(self.moods(), [])

    def test_a_broken_event_never_stops_an_agent(self):
        for text in ("", "nonsense", "{}", '{"session_id": "../../x"}'):
            self.call("claude", text=text)
        self.event("UserPromptSubmit", "../../../escape")
        self.assertEqual([p.parent.name for p in self.home.rglob("*.json")], ["agents"])

    def test_words_are_private(self):
        self.event("Stop", last_assistant_message="Secret")
        self.assertEqual([oct(p.stat().st_mode & 0o777) for p in (self.home / "agents").glob("*.json")], ["0o600"])

    def test_the_command_answers(self):
        with self.assertRaises(SourceError):
            self.source.ask("Hello")
        script = "import sys; print('You said', sys.stdin.read())"
        source = hooks.Hooks(Settings(command=[sys.executable, "-c", script]), self.home / "agents")
        self.assertTrue(source.talks)
        self.assertEqual(source.ask("hello"), "assistant")
        self.assertEqual(source.look(0).replies, [Reply("assistant", "completed", "You said hello")])
        self.assertEqual(source.look(0).replies, [])
        source.command = [sys.executable, "-c", "raise SystemExit(1)"]
        source.ask("hello")
        self.assertEqual(source.look(0).replies[0].status, "failed")


class ConfigTests(unittest.TestCase):
    def load(self, text):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "config.json"
            if text is not None:
                path.write_text(text)
            return config.load(path)

    def test_works_without_a_file(self):
        self.assertEqual(self.load(None).source, "hooks")
        self.assertEqual(self.load('{"language": "de", "name": "Kim"}').name, "Kim")

    def test_mistakes_are_named(self):
        for text, hint in [
            ('{"langauge": "de"}', "langauge"),
            ('{"language": "fr"}', "language"),
            ('{"source": "x"}', "source"),
            ('{"quiet": ["at night"]}', "quiet"),
            ("{", "config.json"),
        ]:
            with self.assertRaises(SystemExit) as caught:
                self.load(text)
            self.assertIn(hint, str(caught.exception))


if __name__ == "__main__":
    unittest.main()
