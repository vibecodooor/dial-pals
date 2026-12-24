"""Agents that report through bridge/hook.py. Words go to a command of your choice and its answer comes back."""

import json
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
        self.running, self.answers = [], []

    def files(self, now):
        for path in self.folder.glob("*.json") if self.folder.exists() else ():
            try:
                data = json.loads(path.read_text())
                if now - data.get("at", 0) < FORGET:
                    yield path.stem, data
                else:
                    path.unlink()  # Its agent ended without a word.
            except (OSError, ValueError):
                continue  # It was just replaced or taken away.

    def look(self, now):
        view, helpers, chats = View(), {}, {}
        while self.answers:
            view.replies.append(self.answers.pop(0))
        for text in self.running[:1]:
            view.sessions.append(Session(self.assistant, Path(self.command[0]).stem.capitalize(), "work", text[:80]))
        for name, data in self.files(now):
            age = now - data["at"]
            if "parent" in data:
                helper = Helper(None, data["parent"], data["title"], int(data["since"]))
                helpers.setdefault(helper.parent, []).append(helper)
            elif data.get("mood") in MOODS:
                chats[name] = data, age
        for name, (data, age) in sorted(chats.items(), key=lambda c: (c[1][0]["mood"] != "ask", c[1][0]["mood"] != "work", c[1][1])):
            mood = data["mood"]
            if mood in ("done", "error") and age > FRESH or mood in ("work", "ask") and age > STUCK:
                mood = "idle"
            ended = 0 if data["mood"] in ("work", "ask") else int(data["at"])
            crew = helpers.get(name, []) if not ended else []
            view.helpers += crew
            view.sessions.append(Session(name, data["agent"], mood, data["title"], len(crew), ended, data["words"]))
        view.helpers.sort(key=lambda h: h.since)
        return view

    def ask(self, text):
        """Starts the command. It may take minutes, and until then it is one more chat at work."""
        if not self.command:
            raise SourceError("No command")
        pipes = {"stdin": subprocess.PIPE, "stdout": subprocess.PIPE, "stderr": subprocess.DEVNULL}
        job = subprocess.Popen(self.command, **pipes, text=True, cwd=self.home)
        self.assistant = "assistant"
        self.running.append(text)
        threading.Thread(target=self.wait, args=(job, text), daemon=True).start()
        return self.assistant

    def wait(self, job, text):
        said = ""
        try:
            said = job.communicate(text, timeout=PATIENCE)[0].strip()
        except (OSError, ValueError, subprocess.SubprocessError) as error:
            print("The command failed", type(error).__name__, flush=True)
            job.kill()
        self.answers.append(Reply(self.assistant, "failed" if job.wait() else "completed", said))
        self.running.remove(text)
