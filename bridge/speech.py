"""Reads text aloud with Tiny Voca, a 20 MB voice that runs on the CPU. German and English, no cloud.

It runs as its own process, because the models need packages the bridge does without. One JSON line comes in for each
text. One JSON line goes out with the WAV file and the loudness of every 40 ms, so that the mouth can follow.
"""

import json
import os
import re
import sys
import wave
from pathlib import Path

FRAME = 0.04
GERMAN = set(
    """
    der die das den dem des ein eine einen einem einer und oder aber nicht ist sind war wird ich du er sie
    es wir ihr mit für auf von zu im in am an bei noch nur auch schon jetzt dein deine mein kein keine hat
    habe was wie wo wer wenn dann dass mal bitte danke ja nein
    """.split()
)
ENGLISH = set(
    """
    the a an and or but not is are was were be been i you he she it we they with for on of to in at by from
    this that these those my your his her its our their have has had do does did what how where who when
    then please thanks yes no can will would should there here just
    """.split()
)


def language(text, before="de"):
    """German or English, by the small words that give a sentence away."""
    words = re.findall(r"[a-zäöüß']+", text.lower())
    german = sum(w in GERMAN for w in words) + 2 * bool(re.search("[äöüß]", text.lower()))
    english = sum(w in ENGLISH for w in words)
    return before if german == english else "de" if german > english else "en"


def sentences(text):
    parts = re.split(r"(?<=[.!?…:])(?<!\s\w\.)\s+(?=[\"„“(]?[A-ZÄÖÜ0-9])", text.strip())
    return [p for p in parts if re.search(r"\w", p)]


class Voice:
    def __init__(self, models, pitch=0.0, speed=1.0, german="DE-F", english="F2", language="en"):
        os.environ.setdefault("DIZIONE_DATA", str(models / "phonemizer"))
        sys.path.insert(0, str(models.parent / "packages"))
        import numpy
        import onnxruntime

        self.np = numpy
        self.language = language
        self.pitch, self.speed = pitch, speed
        self.names = {"de": german, "en": english}
        options = onnxruntime.SessionOptions()
        options.intra_op_num_threads = 4
        self.models = {}
        for lang in ("de", "en"):
            meta = json.loads((models / f"tiny-voca-{lang}.json").read_text())
            session = onnxruntime.InferenceSession(
                str(models / f"tiny-voca-{lang}.onnx"), options, providers=["CPUExecutionProvider"]
            )
            self.models[lang] = session, meta
        from tiny_voca import text

        wanted = self.models["de"][1]["frontend_fingerprint"]
        for revision in text.DE_REVISIONS:  # The model only knows the sounds it was trained on.
            text.set_de_revision(revision)
            if text.frontend_fingerprint() == wanted:
                break
        else:
            raise ValueError("The German voice does not match the installed Tiny Voca")

    @staticmethod
    def phonemes(text, lang):
        if lang == "de":
            from tiny_voca.text import phonemize
        else:
            from dizione import phonemize
        return phonemize(text)

    def read(self, text, lang, style):
        """One sentence. A sentence that is too long is cut in the middle."""
        np = self.np
        session, meta = self.models[lang]
        try:
            phones = self.phonemes(text, lang)
        except ValueError:  # Nothing in it can be pronounced.
            return np.zeros(0, np.float32)
        if len(phones.ids) > 480:
            words = text.split()
            if len(words) < 2:
                return np.zeros(0, np.float32)
            half = len(words) // 2
            return np.concatenate(
                [self.read(" ".join(w), lang, style) for w in (words[:half], words[half:])]
            )
        feed = {
            "tokens": np.array([phones.ids], np.int64),
            "stress": np.array([phones.stress], np.int64),
            "voice": np.array([meta["voices"].index(self.names[lang])], np.int64),
            "speed": np.array([self.speed], np.float32),
            "pitch_shift": np.array([self.pitch], np.float32),
            "pitch_range": np.array([1.1], np.float32),
        }
        if "styles" in meta:
            styles = meta["styles"]
            feed["style"] = np.array([styles.index(style) if style in styles else 0], np.int64)
        return session.run(["audio"], feed)[0][0].astype(np.float32)

    def speak(self, text, path, style="neutral"):
        np = self.np
        rate, lang, parts = 24000, self.language, []
        for sentence in sentences(text):
            lang = language(sentence, lang)
            parts += [self.read(sentence, lang, style), np.zeros(int(0.12 * rate), np.float32)]
        sound = np.concatenate(parts) if parts else np.zeros(0, np.float32)
        if not len(sound) or not np.isfinite(sound).all():
            return None
        sound *= min(4.0, 0.89 / max(1e-4, float(np.abs(sound).max())))
        with wave.open(str(path), "wb") as out:
            out.setparams((1, 2, rate, 0, "NONE", ""))
            out.writeframes((sound * 32767).astype("<i2").tobytes())
        step = int(rate * FRAME)
        frames = sound[: len(sound) // step * step].reshape(-1, step)
        loud = np.sqrt((frames**2).mean(axis=1))
        top = max(1e-4, float(np.percentile(loud, 95)))
        return {
            "seconds": round(len(sound) / rate, 2),
            "mouth": [int(v) for v in np.clip(loud / top * 9, 0, 9).round()],
        }


def main():
    settings = json.loads(sys.argv[1])
    voice = Voice(Path(settings.pop("models")), **settings)
    print(json.dumps({"ready": True}), flush=True)
    for line in sys.stdin:
        job = json.loads(line)
        try:
            result = voice.speak(job["text"], job["path"], job.get("style", "neutral"))
        except Exception as exc:  # One odd text must not take the voice away.
            print("Voice", type(exc).__name__, file=sys.stderr, flush=True)
            result = None
        print(json.dumps(result), flush=True)


if __name__ == "__main__":
    main()
