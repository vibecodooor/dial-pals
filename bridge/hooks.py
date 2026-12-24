"""Agents that report through bridge/hook.py. Words go to a command of your choice and its answer comes back."""

import json
import subprocess

from source import Helper, Reply, Session, Source, SourceError, View

MOODS = ("work", "ask", "done", "error", "idle")
FORGET, STUCK, FRESH = 14400, 3600, 15


class Hooks(Source):
    def __init__(self, settings, folder):
        self.folder, self.command, self.home = folder, settings.command, settings.home
        self.talks = bool(settings.command)
        self.ready = []

    def files(self):
        for path in self.folder.glob("*.json") if self.folder.exists() else ():
            try:
                yield path.stem, json.loads(path.read_text())
            except (OSError, ValueError):
                continue  # It was just replaced or taken away.

    def look(self, now):
        view, helpers = View(replies=self.ready), {}
        self.ready = []
        chats = {}
        for name, data in self.files():
            age = now - data.get("at", 0)
            if age > FORGET:
                continue
            if "parent" in data:
                helper = Helper(None, data["parent"], data["title"], int(data["since"]))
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
        if not self.command:
            raise SourceError("No command")
        done = subprocess.run(self.command, input=text, text=True, check=False, capture_output=True, timeout=600, cwd=self.home)
        self.assistant = "assistant"
        self.ready.append(Reply(self.assistant, "failed" if done.returncode else "completed", done.stdout.strip()))
        return self.assistant
