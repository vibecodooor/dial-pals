"""Agents that report through bridge/hook.py. Words go to a command of your choice and its answer comes back."""

import json
import math
import os
import queue
import shutil
import subprocess
import threading
from pathlib import Path

from source import Helper, Reply, Session, Source, SourceError, View

MOODS = ("work", "ask", "done", "error", "idle")
FORGET, STUCK, FRESH = 14400, 3600, 15
PATIENCE = 1800  # For the command.


class Hooks(Source):
    def __init__(self, settings, folder):
        self.folder, self.command, self.home = folder, settings.command, settings.home
        self.talks = bool(settings.command)
        self.words, self.running, self.answers = queue.Queue(), [], []
        if self.talks:
            threading.Thread(target=self.work, daemon=True).start()

    def files(self, now):
        for path in self.folder.glob("*.json") if self.folder.exists() else ():
            try:
                data = json.loads(path.read_text())
                if not isinstance(data, dict) or not math.isfinite(data["at"]):
                    continue
                if now - data["at"] < FORGET:
                    keys = ("parent", "title") if "parent" in data else ("agent", "title", "words")
                    if not all(isinstance(data.get(key), str) for key in keys):
                        continue
                    if "parent" in data:
                        data["since"] = int(data["since"])
                    yield path.stem, data
                else:
                    path.unlink()  # Its agent ended without a word.
            except (OSError, ValueError, KeyError, TypeError, OverflowError):
                continue  # One bad file must not hide the other chats.

    def look(self, now):
        view, helpers, chats = View(), {}, {}
        while self.answers:
            view.replies.append(self.answers.pop(0))
        for text in self.running[:1]:
            view.sessions.append(Session(self.assistant, Path(self.command[0]).stem.capitalize(), "work", text[:80]))
        for name, data in self.files(now):
            age = now - data["at"]
            if "parent" in data:
                helper = Helper(None, data["parent"], data["title"], data["since"])
                helpers.setdefault(helper.parent, []).append(helper)
            elif data.get("mood") in MOODS:
                chats[name] = data, age
        for name, (data, age) in sorted(chats.items(), key=lambda c: (c[1][0]["mood"] != "ask", c[1][0]["mood"] != "work", c[1][1])):
            mood = data["mood"]
            if mood in ("done", "error") and age > FRESH or mood == "work" and age > STUCK:
                mood = "idle"
            ended = 0 if data["mood"] in ("work", "ask") else int(data["at"])
            crew = helpers.get(name, []) if not ended else []
            view.helpers += crew
            view.sessions.append(Session(name, data["agent"], mood, data["title"], len(crew), ended, data["words"]))
        view.helpers.sort(key=lambda h: h.since)
        return view

    def ask(self, text):
        """The command may take minutes. Until it has answered, it is one more chat at work."""
        if not self.command:
            raise SourceError("No command")
        name = self.command[0]
        program = shutil.which(name) if Path(name).name == name else None
        if not program:
            program = shutil.which(str((self.home / os.path.expanduser(name)).absolute()))
        if not program:
            raise SourceError(f"{name} not found")
        self.command = [program, *self.command[1:]]
        self.running.append(text)
        self.words.put(text)
        self.assistant = "assistant"
        return self.assistant

    def work(self):
        """One after another, because the next words may continue the same conversation."""
        while True:
            text = self.words.get()
            self.answers.append(Reply("assistant", *self.run(text)))
            self.running.remove(text)

    def run(self, text):
        pipes = {"stdout": subprocess.PIPE, "stderr": subprocess.DEVNULL}
        try:
            done = subprocess.run(self.command, input=text, text=True, check=False, timeout=PATIENCE, cwd=self.home, **pipes)
        except (OSError, ValueError, subprocess.SubprocessError) as error:
            print("The command failed", type(error).__name__, flush=True)
            return "failed", ""
        return "failed" if done.returncode else "completed", done.stdout.strip()
