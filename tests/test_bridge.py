import json
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from concurrent.futures import Future, ThreadPoolExecutor
from datetime import date, datetime, timedelta
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "bridge"))
import bridge
import day
import t3
import words
from bridge import Boards, Bridge, Dial, FavoriteEar, read_clip
from cards import LONGEST, Card, Choice, clip, plain, trim
from config import Settings
from source import Reply, Session, SourceError
from speech import Voice, language, sentences
from voice import Speaker, feeling, level

BERLIN = [52.5, 13.4]

START = 1767225600  # 2026-01-01, when every finished run below ended.
SCHEMA = """
  CREATE TABLE orchestration_v2_projection_threads(
    thread_id, title, archived_at, deleted_at, payload_json);
  CREATE TABLE orchestration_v2_projection_runtime_requests(
    runtime_request_id, thread_id, kind, status, created_at);
  CREATE TABLE orchestration_v2_projection_turn_items(
    thread_id, run_id, ordinal, type, status, updated_at, payload_json);
  CREATE TABLE orchestration_v2_projection_runs(
    run_id, thread_id, provider, ordinal, status, requested_at, completed_at);
  CREATE TABLE orchestration_v2_projection_subagents(
    run_id, status, child_thread_id, started_at, payload_json);
  CREATE TABLE orchestration_v2_projection_messages(
    message_id, run_id, role, streaming, created_at, payload_json, thread_id);
"""


class Database(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:", check_same_thread=False)
        self.addCleanup(self.db.close)
        self.db.executescript(SCHEMA)

    def thread(self, name, title="", run="running", provider="codex", at=1, **payload):
        self.db.execute(
            "INSERT INTO orchestration_v2_projection_threads VALUES (?,?,NULL,NULL,?)",
            (name, title, json.dumps(payload)),
        )
        ended = None if run == "running" else "2026-01-01T00:00:00Z"
        self.db.execute(
            "INSERT INTO orchestration_v2_projection_runs VALUES (?,?,?,1,?,?,?)",
            (f"run-{name}", name, provider, run, at, ended),
        )

    def ask(self, thread, *questions, kind="user_input", key="q1"):
        self.db.execute(
            "INSERT INTO orchestration_v2_projection_runtime_requests VALUES (?,?,?,'pending',1)",
            (key, thread, kind),
        )
        self.db.execute(
            "INSERT INTO orchestration_v2_projection_turn_items VALUES (?,?,1,'user_input_request','pending',NULL,?)",
            (thread, f"run-{thread}", json.dumps({"requestId": key, "questions": questions})),
        )

    def helper(self, chat, name, at="2026-01-01T00:00:00Z", status="running", words=""):
        self.db.execute(
            "INSERT INTO orchestration_v2_projection_subagents VALUES (?,?,?,?,?)",
            (f"run-{chat}", status, name, at, json.dumps({"title": f"Task {name}"})),
        )
        if words:
            self.db.execute(
                "INSERT INTO orchestration_v2_projection_messages VALUES (?,?,'assistant',0,1,?,?)",
                (f"m-{name}", f"run-{name}", json.dumps({"text": words}), name),
            )

    def resolve(self):
        self.db.execute(
            "UPDATE orchestration_v2_projection_runtime_requests SET status='resolved'"
        )


def question(text="Go on?", *options, **extra):
    return {"id": text, "question": text, "options": [{"label": o} for o in options]} | extra


class ReadingTests(Database):
    def setUp(self):
        super().setUp()
        self.thread("a", "First", at=3)
        self.thread("b", "Second", provider="claudeAgent", at=2)
        self.dial = Dial()
        self.tick()

    def tick(self, dt=0):
        self.dial.refresh(t3.sessions(self.db, START + dt), dt)

    def test_positions(self):
        self.assertEqual(self.dial.state(), "work 1 2 Codex")
        self.dial.turn(-3, 1)
        self.assertEqual(self.dial.state(), "work 2 2 Claude")
        self.tick(2)
        self.assertEqual(self.dial.current.title, "Second")
        self.dial.turn(5, 3)
        self.assertEqual(self.dial.selected, "a")

    def test_helpers_are_counted_not_listed(self):
        self.thread("c", lineage={"relationshipToParent": "subagent"})
        self.thread("d", lineage={"sideChat": True})
        self.thread("e", delegatedFrom={"threadId": "a"})
        for status in ("running", "running", "completed"):
            self.helper("a", "x", status=status)
        items = t3.sessions(self.db, START)
        self.assertEqual([(s.thread, s.helpers) for s in items], [("a", 2), ("b", 0)])

    def test_attention(self):
        self.ask("b", question("Go on?", "Yes"))
        self.tick()
        self.assertEqual(self.dial.state(), "ask 1 2 Claude")
        self.resolve()
        self.db.execute(
            "UPDATE orchestration_v2_projection_runs SET status='completed', completed_at='2026-01-01T00:00:00Z'"
        )
        self.tick(1)
        self.assertEqual(self.dial.state(), "done 2 2 Claude")
        self.tick(31)
        self.assertEqual(self.dial.state(), "idle 1 2 Codex")
        self.tick(15000)
        self.assertEqual(self.dial.state(), "idle 0 0 Pal")

    def test_build(self):
        for command, code, mood in [
            ("swift build", 0, "done"),
            ("pnpm run build", 1, "work"),
            ("echo 'swift build'", 0, "work"),
            ("cargo build || true", 0, "work"),
        ]:
            payload = json.dumps({"input": f'/bin/zsh -lc "{command}"', "exitCode": code})
            self.db.execute("DELETE FROM orchestration_v2_projection_turn_items")
            self.db.execute(
                "INSERT INTO orchestration_v2_projection_turn_items VALUES ('a','run-a',1,'command_execution','completed','2026-01-01T00:00:00Z',?)",
                (payload,),
            )
            self.tick(1)
            self.assertEqual(self.dial.state(), f"{mood} 1 2 Codex")
            self.tick(6)
            self.assertEqual(self.dial.state(), "work 1 2 Codex")

    def test_only_plain_choices_can_be_answered(self):
        """Permissions, secrets, several answers at once and free text stay on the computer."""
        for index, (kind, asked) in enumerate(
            [
                ("command_approval", question("Delete?", "Yes", "No")),
                ("user_input", question("Password?", "x", isSecret=True)),
                ("user_input", question("Which?", "a", "b", multiSelect=True)),
                ("user_input", question("What is its name?")),
            ]
        ):
            self.thread(f"t{index}")
            self.ask(f"t{index}", asked, kind=kind, key=f"k{index}")
        self.ask("a", question("Color?", "Green", "Blue"), key="ok")
        found = t3.pending(self.db, ["a", "t0", "t1", "t2", "t3"])
        self.assertEqual(list(found), ["a"])
        self.assertEqual(found["a"].questions[0].options, ("Green", "Blue"))

    def test_reply_is_the_last_finished_text(self):
        self.assertIsNone(t3.reply(self.db, "run-a"))
        self.db.execute("UPDATE orchestration_v2_projection_runs SET status='completed'")
        for key, role, streaming, text in [
            (1, "assistant", 0, "Looking."),
            (2, "assistant", 0, "Done."),
            (3, "assistant", 1, "half"),
            (4, "user", 0, "Thanks"),
        ]:
            self.db.execute(
                "INSERT INTO orchestration_v2_projection_messages VALUES (?,?,?,?,?,?,NULL)",
                (key, "run-a", role, streaming, key, json.dumps({"text": text})),
            )
        self.assertEqual(t3.reply(self.db, "run-a"), Reply("a", "completed", "Done."))


class FakeDial:
    """Answers like the firmware and lets a test turn, tap, throw and talk."""

    def __init__(self):
        self.texts, self.log = {}, []
        self.card = self.manner = self.voice = self.scene = None
        self.turns = self.touch = 0
        self.clip, self.mode = b"", None
        self.reply = b""

    def write(self, data):
        line, _, payload = data.partition(b"\n")
        word, *rest = line.decode("ascii").split()[1:]
        self.log.append(word)
        if word == "TXT":
            assert len(payload) == int(rest[1]) <= 2400
            self.texts[rest[0]] = payload.decode()
            answer = f"TXT {len(payload)}"
        elif word == "SHOW" and self.mode == "listen":
            answer = "SHOWN 0"
        elif word == "SHOW":
            if self.card != rest[0]:
                self.turns = self.touch = 0
            self.card, self.manner, answer = rest[0], rest[1:], f"SHOWN {rest[0]}"
        elif word == "VOICE":
            self.voice, answer = int(rest[0]), "VOICE"
        elif word == "ENOUGH":
            self.mode, answer = None, "ENOUGH"
        elif word == "HIDE":
            self.card, answer = None, "HIDDEN"
            self.turns = self.touch = 0
        elif word == "LANG":
            answer = "LANG"
        elif word == "PING":
            answer = "PALS 1 Ringo"
        elif word == "SAY":
            answer = "SAID"
        elif word == "DAY":
            self.scene, answer = line.decode(), "DAY"
        elif word == "READ":
            part = self.clip[int(rest[0]) :][:4096]
            self.reply = f"A1 PCM {len(part)}\n".encode() + part
            return
        elif word == "CLEAR":
            self.clip, answer = b"", "CLEARED"
        else:
            self.state = " ".join([word, *rest])
            if self.mode == "listen":
                self.card = None  # The page for listening takes its place.
            answer = f"OK {self.turns} {self.touch} {len(self.clip)} {self.mode or word} {self.card or 0}"
            self.turns = self.touch = 0
        self.reply = f"A1 {answer}\n".encode()

    def read_until(self, _, limit):
        line, _, self.reply = self.reply.partition(b"\n")
        return line + b"\n"

    def read(self, size):
        part, self.reply = self.reply[:size], self.reply[size:]
        return part


class FakeSpeaker:
    ready = True

    def __init__(self):
        self.log = []

    def order(self, text):
        job = Future()
        job.set_result(("sound", f"{len(text) % 10}90"))
        return job

    def play(self, path):
        self.log.append("play")

    def stop(self):
        if self.log[-1:] == ["play"]:
            self.log.append("stop")


class Direct:
    """Runs a job only when the test says so."""

    def __init__(self):
        self.pool = ThreadPoolExecutor(1)
        self.gate = threading.Event()
        self.gate.set()

    def submit(self, work, *args):
        def run():
            self.gate.wait(5)
            return work(*args)

        self.last = self.pool.submit(run)
        return self.last


class BridgeTests(Database):
    def setUp(self):
        super().setUp()
        self.thread("a", "First chat", at=3)
        self.thread("b", "Second chat", at=2)
        self.now = 1000.0
        self.sent, self.answers, self.copied, self.opened = [], [], [], []
        self.words = "Grüße aus Hârșova"
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)

        class Open:
            def __init__(self, db):
                self.execute = db.execute

            def close(self):
                pass

        def start(project, text, *options):
            self.sent.append(("new", text))
            return "fresh", "run-fresh"

        def send(thread, text):
            self.sent.append((thread, text))
            return f"run-{thread}"

        for target, name, value in [
            (t3, "connect", lambda: Open(self.db)),
            (t3, "send", send),
            (t3, "start", start),
            (t3, "show", self.opened.append),
            (t3, "answer", lambda request, given: self.answers.append((request.id, given))),
            (bridge.time, "clock_gettime", lambda which: self.now),
            (bridge.time, "time", lambda: START + self.now - 1000),
            (day, "idle_seconds", lambda: self.idle),
            (Bridge, "copy", staticmethod(lambda text: self.copied.append(text) or self.clipboard)),
        ]:
            patcher = patch.object(target, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.idle, self.clipboard = 0, True
        self.dev, self.pool = FakeDial(), Direct()
        self.addCleanup(self.pool.pool.shutdown)
        self.path = Path(folder.name) / "assistant"
        self.speaker = FakeSpeaker()
        self.settings = Settings(name="Kim", language="en", place=BERLIN, quiet=[], source="t3")
        words.choose("en")
        source = t3.T3(self.settings, Path(folder.name))
        self.bridge = Bridge(self.pool, self.settings, source, lambda clip: self.words, self.speaker)
        with patch("builtins.print"):
            self.bridge.attach(self.dev)
        self.step(20)  # Greetings are over.

    def step(self, seconds=0.1, count=1):
        for _ in range(count):
            self.now += seconds
            with patch("builtins.print"):
                self.bridge.step(self.now)

    def settle(self):
        if self.bridge.jobs:
            self.pool.last.exception(5)
        self.step()

    def talk(self, meanwhile=lambda: None):
        self.dev.mode, self.dev.clip = "listen", b""
        self.step()
        meanwhile()
        self.dev.mode, self.dev.clip = None, bytes(8000)
        self.step()
        self.settle()

    def tap(self):
        self.dev.touch = 1
        self.step()
        self.settle()

    def turn(self, clicks):
        self.dev.turns = clicks
        self.step()

    def test_nothing_is_sent_without_a_tap(self):
        self.talk()
        self.assertEqual(self.dev.texts["b"], self.words)
        self.assertEqual((self.dev.texts["t"], self.dev.texts["c"]), ("To whom?", "Ringo"))
        self.assertEqual(self.sent, [])
        self.step(30)
        self.assertEqual((self.sent, self.copied), ([], []))
        self.step(31)
        self.assertIsNone(self.dev.card)
        self.assertEqual((self.sent, self.copied), ([], [self.words]))

    def test_the_chat_id_is_replaced_in_private(self):
        self.path.write_text("old")
        self.path.chmod(0o644)
        with self.path.open() as old:
            self.talk()
            self.tap()
            self.assertEqual(old.read(), "old")
        self.assertEqual(self.path.stat().st_mode & 0o777, 0o600)
        self.assertEqual(self.path.read_text(), "fresh\n")

    def test_first_words_start_his_chat_and_later_ones_continue_it(self):
        self.talk()
        self.tap()
        self.assertTrue(self.sent[0][1].endswith(self.words) and len(self.sent[0][1]) > 200)
        self.assertEqual(self.path.read_text(), "fresh\n")
        self.thread("fresh", "Ringo", run="completed")
        self.words = "And now?"
        self.step(40)
        self.bridge.close()
        self.talk()
        self.tap()
        self.assertEqual(self.sent[1], ("fresh", "And now?"))

    def test_target_is_fixed_when_he_starts_to_listen(self):
        self.turn(1)
        self.assertEqual(self.bridge.dial.selected, "b")

        def question_arrives():
            self.ask("a", question("Urgent?", "Yes"))
            self.step(2)
            self.assertEqual(self.bridge.dial.selected, "a")

        self.talk(question_arrives)
        self.assertEqual(self.dev.texts["c"], "Second chat")
        self.assertEqual(self.dev.texts["b"], self.words)
        self.tap()
        self.assertEqual(self.sent, [("b", self.words)])

    def test_turning_picks_another_target(self):
        self.talk()
        self.turn(2)
        self.assertEqual(self.dev.texts["c"], "Second chat")
        self.turn(-3)
        self.assertEqual(self.dev.texts["c"], "Just copy")
        self.tap()
        self.assertEqual((self.sent, self.copied), ([], [self.words]))

    def test_he_is_asked_more_often_while_he_is_used(self):
        self.assertEqual(self.bridge.pause(self.now), 0.10)
        self.turn(1)
        self.assertLess(self.bridge.pause(self.now), 0.05)
        self.step(6)
        self.assertEqual(self.bridge.pause(self.now), 0.10)
        self.talk()
        self.step(20)
        self.assertLess(self.bridge.pause(self.now), 0.05)  # The page is still open.

    def test_no_page_appears_while_he_is_busy(self):
        self.pool.gate.clear()
        self.dev.clip = bytes(8000)
        self.step()
        self.ask("a", question("Urgent?", "Yes"))
        self.step(2, count=3)
        self.assertIsNone(self.dev.card)
        self.pool.gate.set()
        self.settle()
        self.assertEqual(self.dev.texts["b"], self.words)

    def test_a_tap_on_a_helper_tells_what_it_does(self):
        self.helper("b", "young", at="2026-01-01T01:00:00Z")
        self.helper("a", "old", words="The **owl** is done.")
        self.helper("a", "gone", status="completed")
        self.step(2)
        self.assertTrue(self.dev.scene.endswith(" 2"))
        self.dev.touch = 4
        self.step()
        self.assertIn("Task old. Helps with First chat", self.dev.texts["b"])
        self.assertIn("Latest: The owl is done.", self.dev.texts["b"])
        self.turn(1)
        self.assertIn("Task young. Helps with Second chat", self.dev.texts["b"])
        self.assertNotIn("Latest", self.dev.texts["b"])
        self.tap()
        self.assertEqual((self.opened, self.sent, self.dev.card), (["young"], [], None))
        self.dev.touch = 6  # Nobody stands there any more.
        self.step()
        self.assertIsNone(self.dev.card)

    def test_two_taps_send_once(self):
        self.turn(1)
        self.talk()
        self.pool.gate.clear()
        self.dev.touch = 1
        self.step()
        self.dev.touch = 1
        self.step()
        self.pool.gate.set()
        self.settle()
        self.step(count=3)
        self.assertEqual((self.sent, self.opened), ([("b", self.words)], []))

    def test_slow_and_failed_sending(self):
        def broken(thread, text):
            raise SourceError("down")

        self.turn(1)
        self.talk()
        with patch.object(t3, "send", broken):
            self.pool.gate.clear()
            self.dev.touch = 1
            self.step()
            for _ in range(5):  # The dial keeps hearing from the computer meanwhile.
                self.dev.log.clear()
                self.step(1)
                self.assertIn("busy", self.dev.log)
            self.pool.gate.set()
            self.settle()
        self.assertTrue(self.dev.state.startswith("fail "))
        self.assertEqual((self.copied, self.bridge.source.waiting), ([self.words], set()))

    def test_locked_database_while_sending(self):
        def locked(_):
            raise sqlite3.OperationalError("database is locked")

        self.talk()
        with patch.object(self.bridge.source, "ask", locked):
            self.tap()
        self.assertEqual((self.sent, self.copied), ([], [self.words]))
        self.assertTrue(self.dev.state.startswith("fail "))

    def test_cable_fails_with_words_on_the_page(self):
        write = self.dev.write

        def broken(data):
            write(data)
            if data.startswith(b"A1 HIDE"):
                self.dev.reply = b""

        for confirm in (True, False):
            self.copied.clear()
            self.turn(1)
            self.talk()
            if confirm:
                self.dev.write, self.dev.touch = broken, 1
                with self.assertRaises(OSError):
                    self.step()
                self.dev.write = write
            with patch("builtins.print"):
                self.bridge.attach(self.dev)
            self.step(20)
            self.assertEqual((self.sent, self.copied, self.dev.card), ([], [self.words], None))

    def test_new_chat_goes_through_him(self):
        self.talk()
        self.turn(-2)
        self.assertEqual(self.dev.texts["c"], "New chat")
        self.tap()
        self.assertEqual(len(self.sent), 1)
        self.assertTrue(self.sent[0][1].endswith(t3.NEW_CHAT + self.words))

    def test_question_is_answered_on_the_dial(self):
        self.ask("b", question("Color?", "Green", "Blue"), question("Size?", "S", "M"))
        self.step(2)
        self.assertEqual([self.dev.texts[s] for s in "tbc"], ["Second chat", "Color?", "Green"])
        self.assertEqual(self.dev.manner, ["c", "3", "1"])
        self.turn(1)
        self.tap()
        self.assertEqual((self.dev.texts["b"], self.answers), ("Size?", []))
        self.tap()
        self.assertEqual(self.answers, [("q1", {"Color?": "Blue", "Size?": "S"})])
        self.step(2, count=3)
        self.assertIsNone(self.dev.card)

    def test_questions_must_fit_without_losing_letters(self):
        for i, asked in enumerate([
            question("Keep if a ≥ b?", "Yes"),
            question("Keep?", "File A→B", "File B"),
            question("Keep?", "File 一", "File 二"),
            question("Keep?", "File A", "File  A"),
            question("W" * 1901, "Yes"),
            question("Keep?", "ü" * 1200),
        ]):
            with self.subTest(i=i):
                self.ask("b", asked, key=f"q{i}")
                self.step(2)
                self.assertEqual(self.dev.manner, ["c", "1", "0"])
                self.tap()
                self.assertEqual((self.opened[-1:], self.answers), (["b"], []))
            self.resolve()
            self.step(2)

    def test_an_unreadable_question_cannot_be_answered_by_voice(self):
        self.ask("b", question("確認", "Yes"))
        self.step(2)
        self.talk()
        self.tap()
        self.assertEqual((self.answers, self.sent, self.opened), ([], [], ["b"]))

    def test_a_wide_option_is_spelled_out_above_the_button(self):
        self.ask("b", question("Which?", "W" * 16 + "A", "W" * 16 + "B"))
        self.step(2)
        self.assertIn("W" * 16 + "A", self.dev.texts["b"])
        self.turn(1)
        self.assertIn("W" * 16 + "B", self.dev.texts["b"])

    def test_question_can_be_answered_by_voice(self):
        self.ask("b", question("Color?", "Green"))
        self.step(2)
        self.words = ""
        self.talk()
        self.step(4)
        self.assertEqual(self.dev.texts["b"], "Color?")  # Not understood, so he asks again.
        self.words = "Rather teal"
        self.talk()
        self.assertEqual((self.dev.texts["t"], self.answers), ("Your answer", []))
        self.tap()
        self.assertEqual((self.answers, self.sent), ([("q1", {"Color?": "Rather teal"})], []))

    def test_question_settled_elsewhere(self):
        self.ask("b", question("Color?", "Green"))
        self.step(2)
        self.assertIsNotNone(self.dev.card)
        self.resolve()
        self.step(2)
        self.assertIsNone(self.dev.card)
        self.tap()
        self.assertEqual(self.answers, [])

    def test_a_tap_counts_only_for_a_page_he_can_see(self):
        self.turn(1)
        self.talk()
        self.dev.card, self.dev.touch = None, 1  # The dial had closed it while the computer slept.
        self.step()
        self.assertEqual((self.sent, self.dev.texts["b"], self.dev.card is not None), ([], self.words, True))
        self.tap()
        self.assertEqual(self.sent, [("b", self.words)])

    def test_long_answers_can_be_told_apart(self):
        now, later = "Delete the old database now", "Delete the old database later"
        self.ask("b", question("What next?", now, later, "Wait"))
        self.step(2)
        self.assertEqual((self.dev.texts["b"], self.dev.texts["c"]), (f"“{now}” What next?", "Delete the…database now"))
        self.turn(1)
        self.assertEqual((self.dev.texts["b"], self.dev.texts["c"]), (f"“{later}” What next?", "Delete the…tabase later"))
        self.turn(1)
        self.assertEqual((self.dev.texts["b"], self.dev.texts["c"]), ("What next?", "Wait"))
        self.turn(-1)
        self.tap()
        self.assertEqual(self.answers, [("q1", {"What next?": later})])

    def test_a_page_that_comes_while_he_begins_to_listen_comes_again(self):
        self.ask("b", question("Color?", "Green"))
        self.dev.mode, self.dev.clip = "listen", b""
        self.step(2)
        self.assertIsNone(self.dev.card)
        self.dev.mode, self.dev.clip = None, bytes(8000)
        self.step()
        self.settle()
        self.assertEqual((self.dev.texts["t"], self.dev.texts["b"]), ("To whom?", self.words))
        self.tap()
        self.step(2)
        self.assertEqual(self.dev.texts["b"], "Color?")

    def test_thrown_away_page_stays_away_until_he_is_tapped(self):
        self.ask("b", question("Color?", "Green"))
        self.step(2)
        self.dev.touch = 2
        self.step()
        self.step(2, count=3)
        self.assertIsNone(self.dev.card)
        self.tap()
        self.assertEqual((self.dev.texts["b"], self.opened), ("Color?", []))

    def test_a_vanished_run_does_not_wait_forever(self):
        self.turn(1)
        self.talk()
        self.tap()
        self.db.execute("DELETE FROM orchestration_v2_projection_runs WHERE run_id='run-b'")
        self.step(2, count=2)
        self.assertFalse(self.bridge.source.waiting)
        self.assertIsNone(self.dev.card)

    def test_he_brings_the_reply(self):
        self.turn(1)
        self.talk()
        self.tap()
        self.assertEqual(self.bridge.source.waiting, {"run-b"})
        self.db.execute(
            "UPDATE orchestration_v2_projection_runs SET status='completed', completed_at='2026-01-01T00:00:00Z' WHERE run_id='run-b'"
        )
        self.db.execute(
            "INSERT INTO orchestration_v2_projection_messages VALUES (1,'run-b','assistant',0,1,?,NULL)",
            (json.dumps({"text": "**All** is `green`. " + "word " * 60}),),
        )
        with patch("builtins.print"):
            self.bridge.attach(self.dev)  # Even when the cable was out meanwhile.
        self.step(20)
        self.assertTrue(self.dev.texts["b"].startswith("All is green."))
        self.assertTrue(self.dev.texts["b"].endswith("word"))  # All of it. The dial turns the leaves.
        self.assertEqual(self.dev.manner, ["r", "1", "0"])
        self.talk()  # Talking to the page answers that chat.
        self.assertEqual(self.dev.texts["c"], "Second chat")

    def test_an_open_reply_comes_back_after_the_cable(self):
        self.bridge.replies.append(Reply("b", "completed", "All green."))
        self.step(2)
        self.assertEqual(self.dev.texts["b"], "All green.")
        with patch("builtins.print"):
            self.bridge.attach(FakeDial())
            self.bridge.attach(self.dev)
        self.step(20)
        self.assertEqual((self.bridge.card.kind, self.dev.texts["b"]), ("reply", "All green."))

    def test_pages_wait_for_him_to_come_back(self):
        self.idle = 2000
        self.step(2)
        self.ask("b", question("Color?", "Green"))
        self.step(2)
        self.step(100, count=10)
        self.assertIsNone(self.dev.card)
        self.idle = 0
        self.step(2)
        self.step(100)
        self.assertIsNotNone(self.dev.card)
        self.step(100)
        self.assertIsNone(self.dev.card)

    def test_same_minute_after_a_pause(self):
        self.dev.log.clear()
        with patch("bridge.datetime") as clock:
            clock.now.return_value = datetime(2030, 3, 5, 15).astimezone()
            self.step(2)
            self.step(1)
            self.assertEqual(self.dev.log.count("DAY"), 1)
            self.step(6)
            self.assertEqual(self.dev.log.count("DAY"), 2)

    def test_a_page_left_open_at_night(self):
        self.ask("b", question("OK?", "OK"))
        self.step(2)
        self.assertIsNotNone(self.dev.card)
        self.idle = 2000
        self.step(200)
        self.assertIsNone(self.dev.card)
        self.idle = 0
        self.step(2)
        self.assertIsNotNone(self.dev.card)
        self.step(200)
        self.assertIsNone(self.dev.card)

    def test_a_hand_on_the_dial_counts_as_being_there(self):
        self.idle = 2000
        self.step(2)
        self.ask("b", question("OK?", "OK"))
        self.step(2, count=5)
        self.assertIsNone(self.dev.card)
        self.dev.turns = 1
        self.step(count=3)
        self.assertIsNotNone(self.dev.card)

    def test_the_time_the_computer_slept_counts(self):
        awake = self.now
        self.idle, self.dev.turns = 2000, 1
        self.step(count=2)
        self.assertTrue(self.bridge.presence.here)
        self.now += 8 * 3600
        with patch.object(bridge.time, "monotonic", lambda: awake), patch("builtins.print"):
            self.bridge.step(bridge.clock())
        self.assertFalse(self.bridge.presence.here)

    @patch("bridge.datetime")
    def test_morning_survives_a_lost_connection(self, clock):
        clock.now.return_value = datetime(2030, 3, 5, 23).astimezone()
        self.idle = 2000
        self.step(2)
        self.dev.log.clear()
        clock.now.return_value = datetime(2030, 3, 6, 8).astimezone()
        self.step(9 * 3600)
        self.assertNotIn("SAY", self.dev.log)
        self.idle = 0
        with patch.object(self.bridge.screen, "say", side_effect=OSError):
            with self.assertRaises(OSError):
                self.step(2)
        self.bridge.attach(self.dev)
        self.step(3)
        self.assertEqual(self.dev.texts["s"], "Good morning!")
        self.step(20)
        self.assertEqual(self.dev.log.count("SAY"), 1)

    def speaking(self, seconds):
        """The recording goes on. Sound arrives at 32000 bytes a second."""
        for _ in range(round(seconds * 10)):
            self.dev.clip += bytes(3200)
            self.step()
            if self.bridge.live and self.bridge.live.job:
                self.bridge.live.job.exception(5)
            if not self.dev.mode:
                return self.step()

    def test_words_appear_while_he_listens(self):
        self.dev.mode, self.dev.clip, self.words = "listen", b"", "Tell the"
        self.speaking(1)
        self.assertEqual(self.dev.texts["w"], "Tell the")
        self.words = "Tell the team now"
        self.speaking(1)
        self.assertEqual(self.dev.texts["w"], self.words)
        self.assertEqual((self.dev.mode, self.sent), ("listen", []))
        self.dev.log.clear()
        self.speaking(6)  # A pause ends it.
        self.assertIsNone(self.dev.mode)
        self.settle()
        self.assertEqual((self.dev.texts["b"], self.dev.texts["t"]), (self.words, "To whom?"))
        self.assertNotIn("HIDE", self.dev.log)  # The page stays while the words settle.

    def test_a_slow_recognizer_gets_to_finish_before_a_pause_counts(self):
        self.dev.mode, self.dev.clip = "listen", b""
        self.speaking(1)
        self.pool.gate.clear()
        self.addCleanup(self.pool.gate.set)
        self.words += " again"
        self.dev.clip += bytes(32000)
        self.step(2)
        self.step(3)
        self.assertEqual(self.dev.mode, "listen")
        self.pool.gate.set()
        self.pool.last.result(5)
        self.step()
        self.assertEqual(self.dev.texts["w"], self.words)

    def test_short_pauses_do_not_end_it(self):
        self.dev.mode, self.dev.clip = "listen", b""
        for said in ("one", "one two", "one two three"):
            self.words = said
            self.speaking(2)
            self.assertEqual(self.dev.mode, "listen")

    def test_silence_ends_without_words(self):
        self.dev.mode, self.dev.clip, self.words = "listen", b"", ""
        self.speaking(8)
        self.assertEqual(self.dev.mode, "listen")
        self.speaking(4)
        self.settle()
        self.assertIsNone(self.dev.mode)
        self.assertTrue(self.dev.state.startswith("quiet "))

    def test_waiting_for_the_words_can_be_given_up(self):
        self.talk()
        draft = self.dev.texts["b"]
        slow = threading.Event()
        self.addCleanup(slow.set)
        self.bridge.recognize = lambda clip: slow.wait(5) and "too late"
        self.dev.mode, self.dev.clip = "listen", b""
        self.step()
        self.dev.mode, self.dev.clip = None, bytes(8000)
        self.step(count=3)
        self.assertTrue(self.dev.state.startswith("busy "))
        self.dev.touch = 2
        self.step(count=2)
        self.assertFalse(self.dev.state.startswith("busy "))
        self.assertEqual((self.bridge.card.kind, self.dev.texts["b"]), ("draft", draft))
        slow.set()
        self.settle()
        self.step(count=3)
        self.assertEqual((self.dev.texts["b"], self.sent), (draft, []))

    def test_talking_again_adds_to_the_draft(self):
        self.words = "Please tidy up"
        self.talk()
        self.words = "but delete nothing."
        self.talk()
        self.assertEqual(self.dev.texts["b"], "Please tidy up but delete nothing.")
        self.words = ""
        self.talk()
        self.assertEqual(self.dev.texts["b"], "Please tidy up but delete nothing.")
        self.tap()
        self.assertTrue(self.sent[0][1].endswith("Please tidy up but delete nothing."))

    def test_talking_again_keeps_the_chosen_chat(self):
        for clicks, chosen in ((2, "Second chat"), (-2, "New chat"), (-1, "Just copy")):
            self.talk()
            self.turn(clicks)
            for _ in range(2):
                self.talk()
                self.assertEqual(self.dev.texts["c"], chosen)
            self.bridge.close()

    def test_words_survive_a_cable_that_fails_while_he_listens(self):
        self.words = "First part"
        self.talk()
        self.words = "and the second"
        self.dev.mode, self.dev.clip = "listen", b""
        self.speaking(1)
        self.dev.mode, self.dev.read = None, lambda size: b""
        self.dev.clip += bytes(8000)
        with self.assertRaises(OSError):
            self.step()
        with patch("builtins.print"):
            self.bridge.attach(self.dev)
        self.assertEqual(self.copied, ["First part and the second"])

    def test_words_on_the_glass_count_when_the_last_try_fails(self):
        def broken(clip):
            raise OSError("gone")

        self.dev.mode, self.dev.clip = "listen", b""
        self.speaking(1)
        self.bridge.recognize = broken
        self.dev.mode = None
        self.step()
        self.settle()
        self.assertEqual(self.dev.texts["b"], self.words)
        self.bridge.close()
        self.talk()
        self.assertTrue(self.dev.state.startswith("fail "))

    def test_no_clipboard_is_not_called_copied(self):
        for works, code in ((True, "copied "), (False, "fail ")):
            self.clipboard = works
            self.talk()
            self.turn(-1)
            self.tap()
            self.assertTrue(self.dev.state.startswith(code), self.dev.state)

    def test_recording_thrown_away_brings_the_page_back(self):
        self.ask("b", question("Color?", "Green"))
        self.step(2)
        self.dev.mode = "listen"
        self.step()
        self.dev.mode, self.dev.card = None, None
        self.step()
        self.assertEqual((self.dev.card is not None, self.dev.texts["b"], self.sent), (True, "Color?", []))

    def test_nothing_understood_brings_the_page_back(self):
        self.ask("b", question("Color?", "Green"))
        self.step(2)
        self.words = ""
        self.talk()
        self.assertTrue(self.dev.state.startswith("quiet "))
        self.assertEqual((self.dev.card is not None, self.dev.texts["b"], self.sent), (True, "Color?", []))
        self.words = "Blue"
        self.talk()
        self.assertEqual(self.dev.texts["b"], "Blue")

    def test_he_reads_aloud_only_after_a_tap_on_his_face(self):
        self.ask("b", question("Color?", "Green"), question("Size?", "S"))
        self.step(2, count=2)
        self.assertEqual(self.speaker.log, [])
        self.dev.touch = 3
        self.step(count=2)
        self.assertEqual((self.speaker.log, self.dev.texts["v"], self.dev.voice), (["play"], "690", 2))
        self.tap()  # The next question is read as well.
        self.step()
        self.assertEqual(self.speaker.log, ["play", "stop", "play"])
        self.dev.touch = 3
        self.step()
        self.assertEqual((self.speaker.log[-1], self.dev.voice), ("stop", 0))

    def test_no_voice_by_itself_in_quiet_hours(self):
        self.bridge.aloud = True
        self.settings.quiet = ["00:00-12:00", "12:00-24:00"]
        self.ask("b", question("Color?", "Green"))
        self.step(2, count=3)
        self.assertEqual(self.speaker.log, [])

    def test_a_missing_player_does_not_cut_the_cable(self):
        def missing(path):
            raise FileNotFoundError(path)

        self.speaker.play = missing
        self.ask("b", question("Color?", "Green"))
        self.step(2)
        self.dev.touch = 3
        self.step(count=3)
        self.assertEqual((self.dev.voice, self.dev.texts["b"]), (1, "Color?"))

    def test_talking_stops_his_voice(self):
        self.ask("b", question("Color?", "Green"))
        self.step(2)
        self.dev.touch = 3
        self.step(count=2)
        self.dev.mode = "listen"
        self.step()
        self.assertEqual(self.speaker.log, ["play", "stop"])

    def test_tap_opens_the_chat(self):
        self.turn(1)
        self.tap()
        self.assertEqual(self.opened, ["b"])

    def test_t3_is_gone(self):
        def gone():
            raise sqlite3.OperationalError

        with patch.object(t3, "connect", gone):
            self.step(2)
            self.assertEqual(self.dev.state, "away 0 0 Pal")
        self.step(2)
        self.assertEqual(self.dev.state, "work 1 2 Codex")


class CardTests(unittest.TestCase):
    def test_text_fits_the_dial(self):
        self.assertEqual(plain("# Titel\n- **Eins**\n\n```sh\nrm -rf\n```\n[Link](https://x.y)"), "Titel Eins Link")
        for word in ("Donaudampfschiff ", "Österreichisches Übergrößenmaß ", "ăâîșț„“…€ "):
            text = trim(word * 300)
            self.assertTrue(len(text) <= LONGEST and len(text.encode()) <= 2300 and text.endswith("…"))
        self.assertEqual(trim("Kurz."), "Kurz.")
        self.assertEqual(clip("Eine 🦉 Eule", 40), "Eine Eule")
        self.assertEqual(clip("x" * 30, 10), "x" * 9 + "…")
        self.assertEqual(clip("Moldau → Hârșova", 40), "Moldau - Hârșova")

    def test_chats_that_start_alike_look_different(self):
        names = ("Quarterly report for the board", "Quarterly report for the bank", "Short")
        card = Card("draft", "", "", [Choice(n, "send", n) for n in names], 0)
        labels = []
        for _ in names:
            labels.append(card.label())
            card.turn(1)
        self.assertEqual(labels, ["Quarterly r…or the board", "Quarterly r…for the bank", "Short"])

    def test_only_letters_the_dial_accepts_name_an_agent(self):
        him = Dial()
        for name, shown in (("my-backup", "mybackup"), ("Übersicht 2", "bersicht2"), ("x" * 40, "x" * 15), ("→", "Agent")):
            him.refresh([Session("a", name, "work")], 0)
            self.assertEqual(him.state(), f"work 1 1 {shown}")


class VoiceTests(unittest.TestCase):
    def test_short_cards_start_in_the_chosen_language(self):
        voice = Voice.__new__(Voice)
        voice.np = None
        for voice.language in ("en", "de"):
            with patch.object(voice, "read", side_effect=StopIteration) as read:
                with self.assertRaises(StopIteration):
                    voice.speak("Build green!", None)
            read.assert_called_once_with("Build green!", voice.language, "neutral")

    def test_a_failed_start_closes_both_pipes(self):
        speaker = Speaker(Path("."))
        with subprocess.Popen(["false"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True) as worker:
            with patch("voice.subprocess.Popen", return_value=worker):
                try:
                    speaker.ask({})
                except OSError:
                    pass
            self.assertTrue(worker.stdin.closed and worker.stdout.closed)

    def test_stop_waits_for_the_player(self):
        speaker = Speaker(Path("."))
        with subprocess.Popen([sys.executable, "-c", "import time; time.sleep(5)"]) as player:
            speaker.player = player
            speaker.stop()
            self.assertIsNotNone(player.returncode)

    def test_a_stuck_voice_is_ended(self):
        with tempfile.TemporaryDirectory() as folder:
            speaker = Speaker(Path(folder), ["true"])
            speaker.python = Path(folder) / "python"
            speaker.python.write_text("#!/bin/sh\nexec sleep 30\n")
            speaker.python.chmod(0o700)
            began = time.monotonic()
            try:
                self.assertIsNone(speaker.ask({}, patience=0.3))
            except OSError:
                pass  # It was gone before the text arrived.
            self.assertLess(time.monotonic() - began, 5)
            self.assertIsNone(speaker.worker)

    def test_language_and_feeling(self):
        self.assertEqual(language("Der Build ist fertig."), "de")
        self.assertEqual(language("The build is green and all tests passed."), "en")
        self.assertEqual(language("Pull Request", "en"), "en")
        self.assertEqual(len(sentences("Um 14.30 Uhr. Dann z. B. morgen? Ja!")), 3)
        self.assertEqual(sentences("… \n"), [])
        self.assertEqual([feeling(t) for t in ("Alles fertig.", "Leider ein Fehler!", "Go on?")], ["happy", "empathetic", "warm"])


class DayTests(unittest.TestCase):
    def test_sun_and_quiet_hours(self):
        self.addCleanup(time.tzset)
        with patch.dict("os.environ", TZ="Europe/Berlin"):
            time.tzset()
            winter, summer = day.sun(date(2026, 12, 21), BERLIN), day.sun(date(2026, 6, 21), BERLIN)
        self.assertTrue(490 < winter[0] < 500 and 949 < winter[1] < 959)  # 8:15 and 15:54.
        self.assertGreater(summer[1] - summer[0], 930)
        settings = Settings(quiet=["22:30-07:00", "13:00-14:30"])
        times = [(3, 0), (8, 0), (13, 0), (14, 29), (14, 30), (23, 0)]
        quiet = [settings.silent(datetime(2026, 12, 23, *t)) for t in times]
        self.assertEqual(quiet, [True, False, True, True, False, True])
        self.assertEqual(day.flags(datetime(2026, 12, 24, 10), False), day.ADVENT | day.CHRISTMAS)

    def test_seasons_turn_around_in_the_south(self):
        noon = datetime(2026, 7, 1, 12).astimezone()
        seasons = [day.describe(noon, True, 0, place, False).split()[4] for place in (BERLIN, [-33.9, 151.2])]
        self.assertEqual(seasons, ["2", "0"])

    def test_presence(self):
        him, now = day.Presence(), datetime(2026, 12, 23, 9).astimezone()
        self.assertEqual(him.update(0, now).text, "Good morning!")
        self.assertIsNone(him.update(30, now))
        self.assertIsNone(him.update(1000, now))
        self.assertFalse(him.here)
        back = him.update(0, now + timedelta(hours=3))
        self.assertEqual((back.text, back.act), ("Enjoy your meal!", "arrive"))
        self.assertEqual(him.update(0, now + timedelta(hours=16)).text, "Off to bed?")
        self.assertIsNone(him.update(0, now + timedelta(hours=16, minutes=5)))
        done = [Session("a", "Codex", "idle", ended=int(him.left.timestamp()) + 5)] * 2
        ask = [Session("b", "Codex", "ask")]
        self.assertEqual(day.recap(done + ask, him.left), "2 done, 1 question")


class CableTests(unittest.TestCase):
    def test_other_boards_are_asked_once(self):
        class Board(FakeDial):
            opened, name = 0, b""

            def write(self, data):
                self.reply = self.name

            def reset_input_buffer(self):
                pass

            def __enter__(self):
                return self

            def __exit__(self, *_):
                pass

            close = __exit__

        port = type("Port", (), {"serial_number": "one", "device": "/dev/x", "vid": 0x303A, "pid": 0x1001})
        plugged, board, served = [port], Board(), []

        def plug(*_, **__):
            board.opened += 1
            return board

        def serve(dev):
            served.append(dev)
            raise bridge.PortError("unplugged")

        ports = Boards()

        def rounds(count):
            for _ in range(count):
                for found in ports.look():
                    ports.visit(found, serve)

        with (
            patch.object(bridge.list_ports, "comports", lambda: plugged),
            patch.object(bridge.serial, "Serial", plug),
            patch("builtins.print"),
        ):
            rounds(6)  # It may still be starting, so silence gets three chances.
            self.assertEqual((board.opened, served), (3, []))
            plugged.clear()
            rounds(1)
            plugged.append(port)
            board.name = b"A1 HELLO\n"
            rounds(3)
            self.assertEqual((board.opened, served), (4, []))
            plugged.clear()
            rounds(1)
            plugged.append(port)
            board.name = b"A1 PALS 1 Olive\n"
            rounds(3)
            self.assertEqual((board.opened, len(served)), (7, 3))
            board.name = b""  # Known, but silent for a while.
            rounds(6)
            self.assertEqual(board.opened, 13)
            port.device = "/dev/y"  # The same dial gets a new name after sleep.
            rounds(4)
            board.name = b"A1 PALS 1 Olive\n"
            rounds(1)
            self.assertEqual(len(served), 4)

    def test_silence(self):
        self.assertEqual(level(bytes(8000)), (bytes(8000), 0))

    @patch("bridge.request")
    def test_ear(self, request):
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / "ear"
            request.return_value = "EAR 0"
            FavoriteEar(path).sync(None)
            self.assertFalse(path.exists())
            request.return_value = "EAR -2"
            FavoriteEar(path).sync(None)
            self.assertEqual(path.read_bytes(), b"-2\n")
            FavoriteEar(path).sync(None)
            request.assert_called_with(None, "EAR -2")
            request.return_value = "EAR 5"
            with self.assertRaises(OSError):
                FavoriteEar(path).sync(None)
            self.assertEqual(path.read_bytes(), b"-2\n")
            path.write_bytes(b"bad")
            self.assertEqual(FavoriteEar(path).bias, 0)

    def test_voice(self):
        dev = FakeDial()
        dev.clip = bytes(range(256)) * 32
        self.assertEqual(read_clip(dev, bytearray(), 8192), bytes(range(256)) * 32)
        self.assertEqual((dev.log[-1], dev.clip), ("CLEAR", b""))
        for wrong in (7998, 8001, 1920002):
            with self.assertRaises(OSError):
                read_clip(dev, bytearray(), wrong)
        dev.clip = bytes(8000)
        dev.read = lambda n: bytes(n - 1)
        with self.assertRaises(OSError):
            read_clip(dev, bytearray(), 8000)


if __name__ == "__main__":
    unittest.main()
