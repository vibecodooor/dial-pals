"""The link between the dial and the agents on this computer. Start it with python3 dial.py bridge."""

import os
import re
import shutil
import sqlite3
import subprocess
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

import config
import day
import serial
from cards import Card, Choice, clip, plain, spoken, trim
from config import FOLDER, STATUS
from hooks import Hooks
from serial.tools import list_ports
from source import SourceError
from voice import Recognizer, Speaker
from words import tell

try:
    from termios import error as PortError  # Not an OSError, although it means the same.
except ImportError:
    PortError = OSError
TROUBLE = (OSError, PortError, ValueError, subprocess.SubprocessError)

LONGEST_CLIP = 1_920_000
PIECE = 19_200  # Listen again after this many new bytes, 0.6 seconds.
CARD_SECONDS = {"draft": 60, "ask": 180, "reply": 240, "helper": 60}


# ---- The cable ----


class Stranger(OSError):
    """A board of the same kind that runs something else."""


class Silence(OSError):
    """A board that does not answer. It may still be starting."""


class Boards:
    """USB ports worth a try. Opening a port can restart a board, so nobody's other project is asked again and again."""

    ROUNDS = 3  # So often a silent board is asked.

    def __init__(self):
        self.known, self.tries = set(), {}

    def look(self):
        ports = [p for p in list_ports.comports() if (p.vid, p.pid) == (0x303A, 0x1001)]
        connected = {p.serial_number or p.device for p in ports}
        self.tries = {k: n for k, n in self.tries.items() if k in connected}
        return [p for p in ports if self.tries.get(p.serial_number or p.device, 0) < self.ROUNDS]

    def visit(self, port, serve):
        key = port.serial_number or port.device  # The same dial can return on a different port.
        try:
            with connect(port.device) as dev:
                self.known.add(key)
                serve(dev)
        except TROUBLE as error:
            print(datetime.now().isoformat(timespec="seconds"), "Link", type(error).__name__, error, flush=True)
            if key in self.known or not isinstance(error, (Stranger, Silence)):
                return
            self.tries[key] = self.ROUNDS if isinstance(error, Stranger) else self.tries.get(key, 0) + 1
            if self.tries[key] >= self.ROUNDS:
                print(f"{port.device} is left alone until it is plugged in again.", flush=True)


def request(dev, line, payload=b""):
    dev.write(f"A1 {line}\n".encode("ascii") + payload)
    reply = dev.read_until(b"\n", 96)
    if not reply.startswith(b"A1 ") or not reply.endswith(b"\n"):
        raise OSError("Incomplete reply")
    return reply[3:].strip().decode("ascii")


def connect(path):
    dev = serial.Serial(path, 115200, timeout=1, write_timeout=1, exclusive=True)
    try:
        for attempt in range(4):  # Opening the port can restart the dial. It needs two seconds.
            dev.reset_input_buffer()
            try:
                name = request(dev, "PING")
                break
            except OSError:
                if attempt == 3:
                    raise Silence("This board does not answer") from None
        if name == "EMPTY":
            raise OSError("There is no whole character on the dial. Run dial.py flash again")
        if not name.startswith("PALS 1 "):
            raise Stranger("This board does not run Dial Pals")
        return dev
    except Exception:
        dev.close()
        raise


def fetch(dev, clip, length):
    """Append the next piece of a recording that may still be running."""
    reply = re.fullmatch(r"PCM (\d{1,4})", request(dev, f"READ {len(clip)}"))
    size = int(reply[1]) if reply else 0
    if not 0 < size <= 4096 or size % 2 or length > LONGEST_CLIP:
        raise OSError("Unexpected recording response")
    chunk = dev.read(size)
    if len(chunk) != size:
        raise OSError("Incomplete recording")
    clip.extend(chunk)


def read_clip(dev, clip, length):
    if not 8000 <= length <= LONGEST_CLIP or length % 2:
        raise OSError("Invalid recording size")
    while len(clip) < length:
        fetch(dev, clip, length)
    if request(dev, "CLEAR") != "CLEARED":
        raise OSError("Recording clear failed")
    return clip


@dataclass(frozen=True)
class Event:
    turns: int
    tap: bool
    away: bool  # A page was swiped off the screen.
    aloud: bool  # A tap on his face: read this to me, or be quiet.
    helper: int | None  # Which of the little ones was touched.
    length: int
    mode: str
    page: int  # The page that can be seen, or 0.


class Screen:
    """Everything the bridge can put on the dial. Text is only sent when it changed."""

    def __init__(self, dev):
        self.dev = dev
        self.texts = {}
        self.card = 0
        self.scene = None

    def write(self, slot, text):
        if self.texts.get(slot) == text:
            return
        data = text.encode()
        if request(self.dev, f"TXT {slot} {len(data)}", data) != f"TXT {len(data)}":
            raise OSError("Text not accepted")
        self.texts[slot] = text

    def show(self, card, fresh):
        if fresh:
            self.card = self.card % 9999 + 1
        for slot, text in zip("tbc", card.face(), strict=True):
            self.write(slot, text)
        reply = request(self.dev, f"SHOW {self.card} {card.manner()}")
        if reply not in (f"SHOWN {self.card}", "SHOWN 0"):
            raise OSError("Card not accepted")
        return reply != "SHOWN 0"  # He just started to listen, and nobody has seen this page.

    def hide(self):
        if request(self.dev, "HIDE") != "HIDDEN":
            raise OSError("Card not hidden")

    def voice(self, level, beats=""):
        """0: silent. 1: he reads the next page too. 2: he starts now, with one digit for every 40 ms."""
        if level == 2:
            self.write("v", beats[:2300])
        if request(self.dev, f"VOICE {level}") != "VOICE":
            raise OSError("Voice not accepted")

    def say(self, moment):
        self.write("s", clip(moment.text, 20))
        if request(self.dev, f"SAY {moment.act}") != "SAID":
            raise OSError("Moment not accepted")

    def around(self, scene):
        if scene != self.scene and request(self.dev, scene) != "DAY":
            raise OSError("Day not accepted")
        self.scene = scene

    def poll(self, state):
        reply = re.fullmatch(
            r"OK (-?\d{1,3}) ([0-6]) (\d{1,7}) ([a-z]+) (\d{1,4})", request(self.dev, state)
        )
        if not reply:
            raise OSError("Invalid event")
        turns, touch, length = map(int, reply.groups()[:3])
        helper = touch - 4 if touch > 3 else None
        return Event(turns, touch == 1, touch == 2, touch == 3, helper, length, reply[4], int(reply[5]))


# ---- What he remembers ----


def store(path, text):
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
            tmp.write(text.encode())
        os.replace(tmp.name, path)
    except OSError:
        print("Could not save", path.name, flush=True)


class FavoriteEar:
    def __init__(self, path):
        self.path = path
        try:
            value = path.read_text().strip()
            self.bias = int(value) if re.fullmatch(r"-?[0-4]", value) else 0
        except (OSError, UnicodeError):
            self.bias = 0

    def sync(self, dev):
        reply = request(dev, f"EAR {self.bias}")
        if not re.fullmatch(r"EAR -?[0-4]", reply):
            raise OSError("Invalid ear preference")
        current = int(reply.split()[1])
        if current != self.bias:
            self.bias = current
            store(self.path, f"{current}\n")


# ---- What he shows ----


class Dial:
    def __init__(self):
        self.items = []
        self.selected = None
        self.manual_until = 0

    def refresh(self, items, now):
        previous = {s.thread: s.mood for s in self.items}
        self.items = items
        if not items:
            self.selected = None
            return
        new_request = next(
            (s for s in items if s.mood == "ask" and previous.get(s.thread) != "ask"), None
        )
        if new_request or not self.current:
            self.selected = (new_request or items[0]).thread
        elif now >= self.manual_until and self.current.mood == "idle":
            self.selected = items[0].thread

    def turn(self, clicks, now):
        if self.items and clicks:
            self.manual_until = now + 30
            self.selected = self.items[(self.index() + clicks) % len(self.items)].thread

    def follow(self, thread, now):
        self.selected, self.manual_until = thread, now + 30

    @property
    def current(self):
        return next((s for s in self.items if s.thread == self.selected), None)

    def index(self):
        return next((i for i, s in enumerate(self.items) if s.thread == self.selected), 0)

    def state(self, override=None):
        if not self.items:
            return f"{override or 'idle'} 0 0 Pal"
        i = self.index()
        session = self.items[i]
        agent = re.sub(r"[^A-Za-z0-9]", "", session.agent)[:15] or "Agent"  # The dial takes nothing else.
        return f"{override or session.mood} {i + 1} {len(self.items)} {agent}"


@dataclass(frozen=True)
class Aim:
    """Where dictated words should go. Fixed when the recording starts."""

    act: str
    thread: str | None = None
    card: Card | None = None


class Live:
    """A recording that is still running, and what was understood so far."""

    PAUSE, SILENCE = 2.4, 9.0

    def __init__(self, now):
        self.clip, self.words = bytearray(), ""
        self.tried, self.job = 0, None
        self.asked = self.changed = now

    def hear(self, words, now):
        if words == self.words or not words:
            return False
        self.words, self.changed = words, now
        return True

    def over(self, now):
        """True after a pause. The recognizer has listened again since the last new word."""
        limit = self.PAUSE if self.words else self.SILENCE
        return not self.job and now - self.changed > limit and self.asked > self.changed + 1


class Bridge:
    """One pass reads T3, updates the dial and handles one event. Slow work runs in the pool."""

    def __init__(self, pool, settings, source, recognize, speaker):
        self.pool, self.settings, self.source = pool, settings, source
        self.recognize, self.speaker = recognize, speaker
        self.dial, self.presence = Dial(), day.Presence()
        self.name = "Pal"
        self.dev = self.screen = self.card = None
        self.aim = Aim("pal")
        self.jobs = []
        self.replies = []
        self.requests, self.asked, self.crew = {}, set(), []
        self.moments = []
        self.refresh_at = self.flash_until = self.used_until = 0
        self.touched = -day.AWAY  # When somebody last used the dial. That counts as being there, too.
        self.flash_code = None
        self.offline = self.listening = False
        self.aloud, self.reading = False, None
        self.live = self.hearing = None
        self.shown = None

    def attach(self, dev):
        """Start over on a dial that was just plugged in. Unsent words and open answers are kept."""
        self.shelve(self.live.words if self.live else "")
        if self.dev is None:
            self.moments = [(time.monotonic(), day.Moment(tell("arrived"), "hop"))]
        self.dev, self.screen = dev, Screen(dev)
        self.shown = None
        self.listening, self.live = False, None
        self.hush()
        self.refresh_at = 0
        self.last_poll = time.time()
        self.asked.clear()
        if request(dev, f"LANG {self.settings.language}") != "LANG":
            raise OSError("Install the current firmware")
        name = self.settings.name
        self.screen.write("g", clip(tell("greeting", name=f", {name}" if name else ""), 24))
        self.screen.hide()

    # -- Looking around

    def look(self, now):
        self.refresh_at = now + 1
        self.name = request(self.dev, "PING").split(" ", 3)[-1]  # Somebody else may have moved in.
        try:
            view = self.source.look(time.time())
            items, self.requests, self.crew = view.sessions, view.requests, view.helpers
            self.replies += view.replies
            self.offline = False
        except (sqlite3.Error, ValueError, KeyError):
            items, self.offline = [], True
        self.dial.refresh(items, now)
        local = datetime.now().astimezone()
        left = self.presence.left
        greeting = self.presence.update(min(day.idle_seconds(), now - self.touched), local)
        self.moments = [m for m in self.moments if self.presence.here and (m[1].act == "arrive" or now < m[0] + 15)]
        if greeting:
            self.moments = [(now, greeting)]
            news = day.recap(items, left) if left else ""
            if news:
                self.moments.append((now + 4, day.Moment(news, "nod")))
        helpers = sum(s.helpers for s in items)
        quiet = self.settings.silent(local)
        self.screen.around(day.describe(local, self.presence.here, helpers, self.settings.place, quiet))

    def tend(self, now):
        """Close cards that are settled or ignored, then offer the next one."""
        if self.listening:
            return
        card = self.card
        if card and card.request and not card.text and not self.offline:
            open_request = self.requests.get(card.request.thread)
            if not open_request or open_request.id != card.request.id:
                self.close()
        if self.card and now >= self.card.until:
            if not self.presence.here and (self.card.request or self.card.reply):
                self.hush()
                self.screen.hide()
                return self.shelve()
            if self.card.kind == "draft":
                self.keep(self.card.text, now)
            self.close()
        if self.card or self.jobs or not self.presence.here:
            return
        for request in self.requests.values():
            if request.id not in self.asked:
                return self.ask(request, now)
        if self.replies:
            self.bring(self.replies.pop(0), now)

    # -- Cards

    def present(self, card):
        self.card = card
        if not self.screen.show(card, fresh=True):
            self.shelve()

    def shelve(self, more=""):
        """A page that cannot stay. Its words go to the clipboard, questions and answers come again later."""
        card, self.card = self.card, None
        if words := f"{card.text if card else ''} {more}".strip():
            self.copy(words)
        if card and card.request:
            self.asked.discard(card.request.id)
        if card and card.reply:
            self.replies.insert(0, card.reply)

    def open(self, card):
        self.hush()
        self.present(card)
        if not self.card:
            return
        print("Card", card.kind, len(card.choices), flush=True)
        if self.aloud and card.kind != "draft" and not self.settings.silent(datetime.now()):
            self.read()

    def close(self):
        self.hush()
        self.screen.hide()  # When the cable fails here, attach() still finds the words.
        self.card = None

    def until(self, kind, now):
        return now + CARD_SECONDS[kind]

    def title(self, thread):
        return next((s.title or s.agent for s in self.dial.items if s.thread == thread), "") or "Chat"

    def ask(self, request, now, part=0, given=None):
        self.asked.add(request.id)
        question = request.questions[part]
        title = self.title(request.thread)
        text = " ".join(question.text.split())
        show = Choice(tell("on computer"), "show", request.thread)
        choices = [Choice(" ".join(o.split()), "answer", o) for o in question.options] + [show]
        pages = [(title, f"“{c.label}” {text}" if c.long and c != show else text) for c in choices]
        # Allow for wide words wrapping across the dial's 24 leaves.
        if (
            not text or any(not c.label or spoken(c.label) != c.label for c in choices)
            or len({c.label for c in choices}) != len(choices)
            or any(len(body) > 1000 or trim(body) != body for _, body in pages)
        ):
            text, choices, pages = tell("unreadable"), [show], []
        elif all(body == text for _, body in pages):
            pages = []  # Turning the knob need not start the voice again.
        self.open(
            Card(
                *("ask", title, text, choices),
                self.until("ask", now),
                request=request,
                part=part,
                given=given or {},
                pages=pages,
            )
        )

    def bring(self, reply, now):
        text = reply.text if reply.status == "completed" else ""
        body = (plain(text) or tell("unreadable")) if text else tell("failed")
        title = self.name if reply.thread == self.source.assistant else self.title(reply.thread)
        self.open(Card("reply", title, body, [self.further(reply.thread)], self.until("reply", now), reply=reply))

    def further(self, thread):
        return Choice(tell("open"), "show", thread) if self.source.opens else Choice(tell("fine"), "close")

    def introduce(self, index, now):
        """Who the little one is. The knob goes on to the others."""
        if index >= len(self.crew):
            return  # Just finished and gone.
        crew = self.crew[index:] + self.crew[:index]
        pages = []
        for helper in crew:
            minutes = max(1, round((time.time() - helper.since) / 60))
            title = spoken(helper.title) or tell("nameless")
            body = tell("helps", title=title, chat=self.title(helper.parent), n=minutes)
            words = plain(helper.words)
            pages.append((tell("helper"), f"{body} {tell('lately', words=words)}" if words else body))
        choices = [self.further(h.thread or h.parent) for h in crew]
        self.open(Card("helper", *pages[0], choices, self.until("helper", now), pages=pages))

    def draft(self, words, aim, now):
        if aim.act == "answer":
            title = tell("your answer")
            choices = [Choice(tell("answer"), "answer", words), Choice(tell("discard"), "close")]
        else:
            title = tell("to whom")
            pal = [Choice(self.name, "pal")] if self.source.talks else []
            chats = [
                Choice(s.title or s.agent, "send", s.thread)
                for s in self.dial.items
                if self.source.chats and s.thread != self.source.assistant
            ]
            first = [c for c in chats if aim.act == "send" and c.target == aim.thread]
            if aim.act == "send" and not first:
                first = [Choice(self.title(aim.thread), "send", aim.thread)]
            rest = [c for c in chats if c not in first]
            fresh = [Choice(tell("new chat"), "new")] if self.source.chats else []
            choices = [*first, *pal, *rest, *fresh, Choice(tell("copy"), "keep")]
        index = next((i for i, c in enumerate(choices) if c.act == aim.act), 0)
        origin = aim.card
        self.open(
            Card(
                *("draft", title, words, choices, self.until("draft", now)),
                index=index,
                text=words,
                request=origin.request if origin else None,
                part=origin.part if origin else 0,
                given=origin.given if origin else {},
            )
        )

    def confirm(self, now):
        card, choice = self.card, self.card.choice
        text = card.text
        self.close()
        print("Card", card.kind, choice.act, flush=True)
        if choice.act == "answer":
            question = card.request.questions[card.part]
            given = card.given | {question.key: choice.target}
            if card.part + 1 < len(card.request.questions):
                return self.ask(card.request, now, card.part + 1, given)
            self.run(
                lambda: self.source.answer(card.request, given),
                lambda _: self.flash("sent"),
                lambda: self.lost(text),
            )
        elif choice.act == "show":
            self.reveal(choice.target)
        elif choice.act == "keep":
            self.keep(text, now)
        elif choice.act != "close":
            work = {
                "send": lambda: self.source.send(choice.target, text),
                "pal": lambda: self.source.ask(text),
                "new": lambda: self.source.begin(text),
            }[choice.act]
            self.run(work, self.sent, lambda: self.lost(text))

    def sent(self, thread):
        self.dial.follow(thread, time.monotonic())
        self.refresh_at = 0
        self.flash("sent")

    def lost(self, text):
        """Nothing is sent twice on its own. The words stay on the clipboard instead."""
        if text:
            self.copy(text)
        self.flash("fail")

    def reveal(self, thread):
        self.run(lambda: self.source.show(thread), lambda _: None, lambda: self.flash("away"))
        print("Opened a chat", flush=True)

    # -- Words

    @staticmethod
    def copy(text):
        """Returns whether the words are on the clipboard now."""
        env = dict(os.environ, LC_CTYPE="UTF-8")
        for command in (["pbcopy"], ["wl-copy"], ["xclip", "-selection", "clipboard"], ["clip.exe"]):
            if shutil.which(command[0]):
                try:
                    subprocess.run(command, input=text.encode(), check=True, timeout=2, env=env)
                    return True
                except (OSError, subprocess.SubprocessError) as error:
                    print("Could not copy", type(error).__name__, flush=True)
        return False

    def keep(self, text, now):
        self.flash("copied" if self.copy(text) else "fail")

    def target(self, now):
        card = self.card
        if card and card.kind == "ask":
            return Aim("answer" if len(card.choices) > 1 else "show", card=card)
        if card and card.kind == "draft":  # More words for the same draft. The choice stays as it is.
            act, target = card.choice.act, card.choice.target
            return self.aim if card.request else Aim(act, target if act == "send" else None)
        thread = None
        if card and card.kind == "reply":
            thread = card.choice.target
        elif self.dial.selected and now < self.dial.manual_until:
            thread = self.dial.selected
        if thread and self.source.chats and thread != self.source.assistant:
            return Aim("send", thread)
        return Aim("pal")

    def heard(self, words, aim, before="", card=None):
        if aim.act == "show":
            return self.present(aim.card)
        if words:
            self.draft(f"{before} {words}".strip(), aim, time.monotonic())
        else:
            self.unheard(aim, before, card)

    def unheard(self, aim, before="", card=None):
        """Nothing was understood. What was there before comes back."""
        if before:
            return self.draft(before, aim, time.monotonic())
        if card:
            self.present(card)
            return self.flash("quiet")
        self.close()
        if aim.card and aim.card.request:
            self.asked.discard(aim.card.request.id)
        self.flash("quiet")

    def missed(self, said, aim, before, card):
        """The recognizer failed at the end. What it understood on the way still counts."""
        self.heard(said, aim, before, card)
        if not said:
            self.flash("fail")

    def abandon(self):
        """Nobody waits for the words any more. The page from before comes back."""
        card, job = self.hearing
        self.jobs.remove(job)
        if card:
            self.open(card)

    def listen(self, event, now):
        """Fetch the recording while it runs, show the words, and end it after a pause."""
        if not self.live:
            self.aim, self.live = self.target(now), Live(now)
            self.hush()
            self.screen.texts.pop("w", None)
        live = self.live
        for _ in range(3):
            if event.length - len(live.clip) >= 4096:
                fetch(self.dev, live.clip, event.length)
        if live.job and live.job.done():
            job, live.job = live.job, None
            if job.exception() is None and live.hear(job.result(), now):
                self.screen.write("w", trim(live.words))
        if live.over(now):
            if request(self.dev, "ENOUGH") != "ENOUGH":
                raise OSError("Recording did not stop")
        elif not live.job and len(live.clip) - live.tried >= PIECE:
            live.tried, live.asked = len(live.clip), now
            live.job = self.pool.submit(self.recognize, bytes(live.clip))

    # -- His voice

    def read(self):
        self.reading = self.speaker.order(self.card.face()[1])

    def hush(self):
        if self.reading:
            self.reading.cancel()
        self.reading = None
        self.speaker.stop()

    def speak(self):
        """Start the sound and the mouth together as soon as the voice is ready."""
        if not self.reading or not self.reading.done():
            return
        job, self.reading = self.reading, None
        result = None if job.exception() else job.result()
        if result and self.card:
            path, beats = result
            try:
                self.speaker.play(path)
            except OSError as error:
                return print("The player does not start:", error, flush=True)
            self.screen.voice(2, beats)

    def toggle(self):
        self.aloud = not self.aloud and self.speaker.ready
        self.hush()
        self.screen.voice(int(self.aloud))
        if self.aloud and self.card:
            self.read()

    # -- Work

    def flash(self, code):
        self.flash_code, self.flash_until = code, time.monotonic() + 3

    def run(self, work, done, failed):
        job = self.pool.submit(work), done, failed
        self.jobs.append(job)
        return job

    def collect(self):
        for job in [j for j in self.jobs if j[0].done()]:
            self.jobs.remove(job)
            future, done, failed = job
            try:
                result = future.result()
            except (
                *(OSError, ValueError, KeyError, sqlite3.Error),
                *(SourceError, subprocess.SubprocessError),
            ) as exc:
                print("Problem", type(exc).__name__, exc, flush=True)
                failed()
            else:
                done(result)

    # -- One pass

    def step(self, now):
        # The dial goes offline after 3.5 seconds. The Mac can pause its monotonic clock in sleep.
        wall = time.time()
        if wall - self.last_poll > 3.5:
            self.refresh_at = 0
            self.screen.scene = self.shown = None
        self.last_poll = wall
        if now >= self.refresh_at:
            self.look(now)
        self.collect()
        self.speak()
        self.tend(now)
        if self.moments and now >= self.moments[0][0] and not self.card and not self.listening:
            self.screen.say(self.moments[0][1])
            self.moments.pop(0)
        current = self.dial.current
        name = current.title or current.agent if current else ""
        self.screen.write("n", clip(name, 26))
        override = (
            "busy"
            if self.jobs
            else self.flash_code
            if now < self.flash_until
            else "away"
            if self.offline
            else None
        )
        state = self.dial.state(override)
        event = self.screen.poll(state)
        touched = event.mode == "listen" or event.turns or event.tap or event.away or event.aloud or event.helper is not None
        if touched:
            self.touched = now
            if not self.presence.here:
                self.refresh_at = 0
        if self.card or self.live or touched:
            self.used_until = now + 5
        shown = (event.mode, *state.split()[1:])
        if shown != self.shown:
            print(datetime.now().isoformat(timespec="seconds"), "Device confirmed", *shown, flush=True)
            self.shown = shown
        self.handle(event, now)

    def pause(self, now):
        """Seconds until the next look at the dial. While somebody uses it, the answer should feel immediate."""
        return 0.03 if now < self.used_until else 0.10

    def handle(self, event, now):
        self.listening = event.mode == "listen"
        if self.listening:
            return self.listen(event, now)
        if event.length and not self.jobs:
            live, card = self.live or Live(now), self.card
            aim = self.aim if self.live else self.target(now)
            clip_bytes = bytes(read_clip(self.dev, live.clip, event.length))
            self.live = self.card = None  # Not earlier. When the cable fails, attach() still finds the words.
            before = card.text if card and card.kind == "draft" else ""  # More words for the same draft.
            job = self.run(
                lambda: self.recognize(clip_bytes),
                lambda words: self.heard(words, aim, before, card),
                lambda: self.missed(live.words, aim, before, card),
            )
            self.hearing = card, job
            return
        self.live = None
        if event.away and not self.card and self.hearing and self.hearing[1] in self.jobs:
            return self.abandon()
        if self.card and event.page != self.screen.card and not event.away and not event.length:
            # The recording over it was thrown away, or the dial had heard nothing from here for a while.
            return self.open(self.card)  # A tap was not meant for a page that nobody could see.
        if event.aloud:
            return self.toggle()
        if self.card:
            if event.away:
                self.close()
            elif event.turns:
                self.card.turn(event.turns)
                self.card.until = max(self.card.until, self.until(self.card.kind, now))
                self.screen.show(self.card, fresh=False)
                if self.card.pages:
                    self.hush()
                    if self.aloud:
                        self.read()
            elif event.tap and not self.jobs:
                self.confirm(now)
            return
        if event.helper is not None and not self.jobs:
            return self.introduce(event.helper, now)
        if event.tap and not event.turns and self.dial.selected and not self.jobs:
            request = self.requests.get(self.dial.selected)
            if request:
                self.ask(request, now)
            elif self.source.opens:
                self.reveal(self.dial.selected)
            elif said := plain(self.dial.current.words):
                body = Card("reply", self.title(self.dial.selected), said, [self.further(None)], self.until("reply", now))
                self.open(body)
        self.dial.turn(event.turns, now)


def serve(dev, bridge, ear):
    flags = request(dev, "INFO").split()[6:]
    if "SHOWN" not in flags:
        raise OSError("Install the current firmware")
    bridge.attach(dev)
    while True:
        now = time.monotonic()
        if now >= bridge.refresh_at and not bridge.listening:
            ear.sync(dev)
        bridge.step(now)
        time.sleep(bridge.pause(now))


def main():
    settings = config.load()
    FOLDER.mkdir(mode=0o700, parents=True, exist_ok=True)
    if settings.source == "t3":
        from t3 import T3

        source = T3(settings, FOLDER)
    else:
        source = Hooks(settings, STATUS)
    home = Path(settings.voice).expanduser() if settings.voice else FOLDER / "voice"
    speaker = Speaker(home, settings.player, language=settings.language)
    ear, ports = FavoriteEar(FOLDER / "ear"), Boards()
    if not settings.recognizer:
        print("No recognizer is set, so he cannot understand what you say. See bridge/README.md.", flush=True)
    with ThreadPoolExecutor(max_workers=4) as pool:
        bridge = Bridge(pool, settings, source, Recognizer(settings.recognizer), speaker)
        while True:
            for port in ports.look():
                ports.visit(port, lambda dev: serve(dev, bridge, ear))
            time.sleep(3)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
