"""Settings from ~/.config/dialpals/config.json. Every line is optional, see bridge/README.md."""

import json
import locale
import os
import re
import tempfile
from dataclasses import dataclass, field, fields
from datetime import datetime
from pathlib import Path

import words

FOLDER = Path(os.environ.get("DIALPALS_HOME") or Path.home() / ".config/dialpals")
STATUS = FOLDER / "agents"  # Hooks leave the state of every agent here.


def store(path, text):
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
            tmp.write(text.encode())
        os.replace(tmp.name, path)
    except OSError:
        print("Could not save", path.name, flush=True)


def around_here():
    """Without a place, the sun rises for the middle of the time zone."""
    offset = datetime(2026, 1, 1).astimezone().utcoffset().total_seconds() / 3600
    return [45.0, offset * 15]


def spoken_here():
    return "de" if (locale.getlocale()[0] or "").lower().startswith(("de", "german")) else "en"


@dataclass
class Settings:
    name: str = ""  # Yours. He says it when he greets you.
    language: str = field(default_factory=spoken_here)  # en or de
    place: list[float] = field(default_factory=around_here)  # Latitude and longitude, for sunrise and sunset.
    quiet: list[str] = field(default_factory=lambda: ["22:30-07:00"])  # He does not vibrate on his own then.
    source: str = "hooks"  # hooks or t3
    command: list[str] = field(default_factory=list)  # Gets your words, prints the answer.
    project: str = "~"  # Where the command runs and new chats start.
    recognizer: list[str] = field(default_factory=list)  # Prints the words in the recording {wav}.
    voice: str = ""  # The folder of the voice, if it is not beside this file.
    player: list[str] = field(default_factory=list)  # Plays a WAV file. Empty for the one of the system.
    t3: dict = field(default_factory=dict)  # Options for new chats, such as {"provider": "codex"}.

    def __post_init__(self):
        if self.language not in words.LANGUAGES:
            raise ValueError(f"language must be one of {', '.join(words.LANGUAGES)}")
        if self.source not in ("hooks", "t3"):
            raise ValueError("source must be hooks or t3")
        for name in ("quiet", "command", "recognizer", "player"):
            value = getattr(self, name)
            if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
                raise ValueError(f'{name} must be a list like ["one", "two"]')
        numbers = isinstance(self.place, list) and [v for v in self.place if type(v) in (int, float)]
        if not numbers or len(numbers) != 2 or len(self.place) != 2 or abs(numbers[0]) > 90 or abs(numbers[1]) > 180:
            raise ValueError("place needs latitude and longitude like [52.5, 13.4]")
        if not all(re.fullmatch(r"\d\d:\d\d-\d\d:\d\d", q) for q in self.quiet):
            raise ValueError('quiet needs times like "22:30-07:00"')
        self.home = Path(self.project).expanduser()

    def silent(self, now):
        minute = now.hour * 60 + now.minute
        for span in self.quiet:
            start, end = (int(t[:2]) * 60 + int(t[3:]) for t in span.split("-"))
            if start <= minute < end if start <= end else minute >= start or minute < end:
                return True
        return False


def load(path=None):
    path = path or FOLDER / "config.json"
    try:
        given = json.loads(path.read_text())
    except FileNotFoundError:
        given = {}
    except ValueError as error:
        raise SystemExit(f"{path}: {error}") from None
    unknown = set(given) - {f.name for f in fields(Settings)}
    if unknown:
        raise SystemExit(f"{path}: unknown setting {', '.join(sorted(unknown))}")
    try:
        settings = Settings(**given)
    except (TypeError, ValueError) as error:
        raise SystemExit(f"{path}: {error}") from None
    words.choose(settings.language)
    return settings
