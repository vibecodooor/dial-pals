import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "bridge"))
import config
import hooks
from config import Settings
from source import SourceError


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

    def test_a_question_of_a_helper_counts(self):
        self.event("UserPromptSubmit")
        self.event("SubagentStart", agent_id="h1", agent_type="Explore")
        self.event("PermissionRequest", agent_id="h1", cwd="/tmp/elsewhere")
        self.assertEqual(self.moods(), [("Claude", "shop", "ask", 1)])
        self.event("PostToolUse")  # Another tool of the chat itself, which goes on beside it.
        self.event("PostToolUse", agent_id="h2")
        self.assertEqual(self.moods()[0][2], "ask")
        self.event("PostToolUse", agent_id="h1", cwd="/tmp/elsewhere")
        self.assertEqual(self.moods(), [("Claude", "shop", "work", 1)])
        self.event("PermissionRequest", agent_id="h1")
        self.event("SubagentStop", agent_id="h1")
        self.assertEqual(self.moods(), [("Claude", "shop", "work", 0)])

    def test_a_tool_that_ran_beside_a_question_does_not_answer_it(self):
        self.event("PermissionRequest")
        self.event("PostToolUse", duration_ms=60_000)
        self.assertEqual(self.moods()[0][2], "ask")
        self.event("PostToolUse", duration_ms=0)
        self.assertEqual(self.moods()[0][2], "work")

    def test_nothing_is_left_of_agents_that_are_gone(self):
        self.event("UserPromptSubmit")
        self.event("SubagentStart", agent_id="h1", agent_type="Explore")
        self.event("Interrupt")
        self.event("UserPromptSubmit")
        self.assertEqual(self.moods(), [("Claude", "shop", "work", 0)])
        self.assertEqual(self.moods(later=4000)[0][2], "idle")
        self.event("PermissionRequest")  # Somebody may be away for hours. The question waits.
        self.assertEqual(self.moods(later=14000)[0][2], "ask")
        self.assertEqual(self.moods(later=20000), [])
        self.assertEqual(list((self.home / "agents").glob("*")), [])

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

    def test_bad_files_do_not_hide_other_chats(self):
        self.event("UserPromptSubmit")
        for i, bad in enumerate([
            {"mood": "work"}, {"parent": "s1"}, {"at": "yesterday"}, {"parent": [], "title": "X", "since": 1}
        ]):
            path = self.home / "agents" / f"bad{i}.json"
            with self.subTest(bad=bad):
                path.write_text(json.dumps({"at": time.time()} | bad))
                self.assertEqual(self.moods(), [("Claude", "shop", "work", 0)])

    def test_scripts_in_the_project_and_at_home(self):
        script = self.home / "reply.sh"
        script.write_text("#!/bin/sh\ncat\n")
        script.chmod(0o700)
        with patch.dict(os.environ, HOME=str(self.home)):
            for name in ("reply.sh", "~/reply.sh", "./reply.sh"):
                with self.subTest(name=name):
                    source = hooks.Hooks(Settings(command=[name], project=str(self.home)), self.home / "agents")
                    source.ask("Hi")
                    end = time.monotonic() + 3
                    while not source.answers and time.monotonic() < end:
                        time.sleep(0.01)
                    self.assertEqual([r.text for r in source.look(time.time()).replies], ["Hi"])

    def test_the_command_answers(self):
        with self.assertRaises(SourceError):
            self.source.ask("Hello")
        script = "import sys; print('You said', sys.stdin.read())"
        source = hooks.Hooks(Settings(command=[sys.executable, "-c", script]), self.home / "agents")
        self.assertTrue(source.talks)

        def answers():
            replies, end = [], time.monotonic() + 10
            while not replies and time.monotonic() < end:
                view = source.look(time.time())
                replies += view.replies
                time.sleep(0.01)
            self.assertEqual(source.look(time.time()).replies, [])
            return [(r.thread, r.status, r.text) for r in replies]

        self.assertEqual(source.ask("hello"), "assistant")
        self.assertEqual(answers(), [("assistant", "completed", "You said hello")])
        source.command = [sys.executable, "-c", "raise SystemExit(1)"]
        source.ask("hello")
        self.assertEqual(answers(), [("assistant", "failed", "")])
        source.command = [str(self.home / "nothing here")]
        with self.assertRaises(SourceError):
            source.ask("hello")
        self.assertEqual(source.look(time.time()).sessions, [])

    def test_others_are_seen_while_the_command_runs(self):
        source = hooks.Hooks(Settings(command=[sys.executable]), self.home / "agents")
        gate, log = threading.Event(), []
        self.addCleanup(gate.set)

        def run(text):
            log.append(f"begin {text}")
            gate.wait(10)
            log.append(f"end {text}")
            return "completed", text

        source.run = run
        source.ask("Tidy my notes")
        source.ask("Then stop")
        self.event("PermissionRequest")
        self.assertEqual([(s.title, s.mood) for s in source.look(time.time()).sessions], [("Tidy my notes", "work"), ("shop", "ask")])
        gate.set()
        replies, end = [], time.monotonic() + 10
        while len(replies) < 2 and time.monotonic() < end:
            replies += source.look(time.time()).replies
            time.sleep(0.01)
        self.assertEqual([r.text for r in replies], ["Tidy my notes", "Then stop"])
        self.assertEqual(log, ["begin Tidy my notes", "end Tidy my notes", "begin Then stop", "end Then stop"])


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
            ('{"quiet": "22:00-07:00"}', "quiet"),
            ('{"place": "Berlin"}', "place"),
            ('{"place": [52.5]}', "place"),
            ('{"place": [520, 13]}', "place"),
            ('{"command": "claude -p"}', "command"),
            ("{", "config.json"),
        ]:
            with self.assertRaises(SystemExit) as caught:
                self.load(text)
            self.assertIn(hint, str(caught.exception))


if __name__ == "__main__":
    unittest.main()
