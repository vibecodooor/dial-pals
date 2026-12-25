"""Listening and speaking, both on this computer.

A program of your choice turns recordings into text. Tiny Voca reads answers aloud through whatever speaker the
computer uses, a Bluetooth speaker for example."""

import json
import math
import re
import shutil
import subprocess
import tempfile
import threading
import wave
from array import array
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
PLAYERS = (["afplay"], ["pw-play"], ["paplay"], ["aplay", "-q"], ["ffplay", "-nodisp", "-autoexit", "-loglevel", "quiet"])


def level(pcm):
    samples = array("h", pcm)
    if len(samples) > 7200:
        del samples[:1280]
    center = round(sum(samples) / len(samples))
    rms = math.sqrt(sum((s - center) ** 2 for s in samples) / len(samples))
    gain = min(32.0, max(1.0, 2700 / max(1, rms)))
    return array(
        "h", (max(-32768, min(32767, round((s - center) * gain))) for s in samples)
    ).tobytes(), round(rms)


def tidy(text):
    """Recognizers like to add time stamps and sounds in brackets."""
    text = re.sub(r"\[[^\]]*\]|\((?:[a-zäöü ]+)\)|♪", " ", text)
    return re.sub(r"\s+", " ", text).strip()


class Recognizer:
    """Runs the command from the settings. {wav} is the recording, 16 kHz mono.

    One at a time, because two that load the same model at once can take it away from each other."""

    def __init__(self, command):
        self.command = command
        self.lock = threading.Lock()

    def __call__(self, pcm):
        if not self.command:
            raise OSError("No recognizer is set, see bridge/README.md")
        pcm, rms = level(pcm)
        if rms < 3:
            return ""
        with self.lock, tempfile.TemporaryDirectory(prefix="dialpals-") as folder:
            audio = Path(folder) / "words.wav"
            with wave.open(str(audio), "wb") as w:
                w.setparams((1, 2, 16000, 0, "NONE", ""))
                w.writeframes(pcm)
            command = [str(Path(p).expanduser()) if p.startswith("~") else p.replace("{wav}", str(audio)) for p in self.command]
            done = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, check=True, timeout=60)
        return tidy(done.stdout)


def feeling(text):
    """How he says it. The German voice knows these styles."""
    lower = text.lower()
    if re.search(r"\b(fehler|leider|kaputt|fehlgeschlagen|nicht geklappt|failed|sorry)\b", lower):
        return "empathetic"
    if re.search(r"\b(fertig|geschafft|grün|läuft|erledigt|super|done|passed)\b", lower) or "!" in text:
        return "happy"
    return "warm"


class Speaker:
    """Keeps the voice loaded in its own process and plays one text at a time."""

    def __init__(self, home, player=(), pitch=0.2, speed=1.05, language="en"):
        self.python, self.models = home / "venv/bin/python", home / "models"
        self.command = list(player) or next((p for p in PLAYERS if shutil.which(p[0])), None)
        self.settings = {"models": str(self.models), "pitch": pitch, "speed": speed, "language": language}
        self.worker = self.player = self.folder = None
        self.pool = ThreadPoolExecutor(1)  # Its own, so that a stuck voice never holds up anything else.

    @property
    def ready(self):
        return bool(self.command) and (self.models.parent / "ready").exists()

    def order(self, text):
        """Prepare a text without waiting for it."""
        self.stop()  # The worker may reuse the sound file once the player has left.
        return self.pool.submit(self.prepare, text)

    def ask(self, job, patience=90):
        fresh = not self.worker or self.worker.poll() is not None
        if fresh:
            if self.worker:
                self.worker.communicate()
            self.worker = subprocess.Popen(
                [self.python, HERE / "speech.py", json.dumps(self.settings)],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                text=True,
            )
        watch = threading.Timer(patience, self.worker.kill)
        watch.start()
        try:
            if fresh and not self.worker.stdout.readline():
                raise OSError("The voice did not start")
            self.worker.stdin.write(json.dumps(job) + "\n")
            self.worker.stdin.flush()
            return json.loads(self.worker.stdout.readline())
        except (OSError, ValueError):
            self.worker.kill()
            self.worker.communicate()
            self.worker = None
            return None
        finally:
            watch.cancel()

    def prepare(self, text):
        """Returns the sound file and one digit of loudness for every 40 ms, or nothing."""
        if not self.folder:
            self.folder = tempfile.TemporaryDirectory(prefix="dialpals-")
        path = Path(self.folder.name) / "say.wav"
        result = self.ask({"text": text, "path": str(path), "style": feeling(text)})
        return (path, "".join(map(str, result["mouth"]))) if result else None

    def play(self, path):
        self.stop()
        self.player = subprocess.Popen([*self.command, path], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def stop(self):
        if self.player and self.player.poll() is None:
            self.player.terminate()
            try:
                self.player.wait(timeout=0.25)
            except subprocess.TimeoutExpired:
                self.player.kill()
                self.player.wait()
        self.player = None
