"""Fetches the voice: Tiny Voca for German and English, about 45 MB, plus the packages it needs.

    python3 dial.py voice

SHA-256 checks cover the models, pronunciation data and source archives. pip installs the named
versions and resolves their dependencies separately, without pinned hashes.
"""

import hashlib
import io
import shutil
import subprocess
import sys
import urllib.request
import zipfile
from pathlib import Path

from config import FOLDER

GERMAN = "https://github.com/marselnenaj/tiny-voca-de/releases/download/v0.2.0"
ENGLISH = "https://huggingface.co/n4ze3m/tiny-voca/resolve/5fe06641d0afecb3c04bc9faca2cf64d9b2b1600"
WORDS = {
    "LICENSE.cmudict": "bd4ce8e44170a5f9f481310ca85c51de3c4f851a65e679b40e603b143bd3542a",
    "LICENSE.homograph-data": "cfc7749b96f63bd31c3c42b5c471bf756814053e847c10f3eb003417bc523d30",
    "align.json": "864763dbd558a864950266b2c30627f1cad203e75062ee842ee63c653e823b75",
    "g2p.json": "c518fd839ea0109c0b2b4f778c17506bf0d7653557b8b8c97a4c8dd9883d4432",
    "g2p.npz": "eb3fd519ff00e72d850928d2fccb968adc36134bca2f3bda09de7e794c2ed01b",
    "homographs.json": "9c3a96fcdf79fa27d1b3686dc6a507c37e4f754966928608ee9ddb617ba39192",
    "lexicon.json": "4d67c1f94b86405a5b8766fb13b8cd92a1371204767dd709582a337e8e0ab334",
    "lexicon.tsv": "3fc930345c6b3cabc533981c4b212fa309eec83913fcdbd42919338270d64b06",
    "sources.json": "f4c54924d30a5bc0bc1e3d7b058adb924484b3fab8541bc8d8bcecfb028fdbad",
}
FILES = {
    "tiny-voca-de.onnx": (f"{GERMAN}/tiny-voca-de.onnx", "6cf45a6f7add6724c74e95f1fe7d1fd4980a0cd4ee13277006d27ea53293fd7d"),
    "tiny-voca-de.json": (f"{GERMAN}/tiny-voca-de.json", "fedd2fc9f426306291bbed055a269d82cf8f75a760de42603c7174909e5e4d59"),
    "tiny-voca-en.onnx": (f"{ENGLISH}/onnx/model.onnx", "fe6d918791a15b82e37465981d7f27a070e46b46635e5a3482fc8dff87a1ae46"),
    "tiny-voca-en.json": (f"{ENGLISH}/config.json", "27bcbf322fc428581f0e959be1c141dd7751c61f4fed5eded326e779b215f69c"),
    **{f"phonemizer/{name}": (f"{ENGLISH}/phonemizer/{name}", digest) for name, digest in WORDS.items()},
}
PACKAGES = [
    "onnxruntime==1.23.2; python_version == '3.10'",
    "onnxruntime==1.32.0; python_version >= '3.11'",
    "numpy==2.2.6; python_version == '3.10'",
    "numpy==2.4.6; python_version == '3.11'",
    "numpy==2.5.5; python_version >= '3.12'",
    "espeakng-loader==0.2.4",
]
SOURCES = {  # Only the code under src/ is needed to read aloud.
    "https://github.com/marselnenaj/tiny-voca-de/archive/32f5e5f5f31f8e41fe4158138626770915c1433e.zip":
        "933b426cd433ebc1deb2e5d113941efa9ed389f3c87e9012959c4b1fcc04a106",
    "https://github.com/n4ze3m/dizione/archive/8cd889e4de7be6bd1dd2e6891344a0729fa14dd4.zip":
        "f7773c30fef90ed3c2f1daa973868b2b26ab4efd82c08340d0e1815a98fca09a",
}


def fitting():
    """ONNX Runtime comes later to each new Python than everybody else."""
    for version in ("3.13", "3.12", "3.11", "3.14", "3.10"):
        if found := shutil.which(f"python{version}"):
            return found
    if sys.version_info[:2] <= (3, 14):
        return sys.executable
    raise SystemExit("The voice needs Python 3.10 to 3.14 beside this one, for example: brew install python@3.13")


def checked(data, name, digest):
    if hashlib.sha256(data).hexdigest() != digest:
        raise SystemExit(f"{name} failed its SHA-256 check.")
    return data


def fetch(url, path, digest):
    if path.exists():
        checked(path.read_bytes(), path, digest)
        return
    print("Fetching", path.name, flush=True)
    path.parent.mkdir(parents=True, exist_ok=True)
    with urllib.request.urlopen(url, timeout=60) as answer:
        data = checked(answer.read(), path.name, digest)
    part = path.with_suffix(".part")
    part.write_bytes(data)
    part.replace(path)


def unpack(url, folder):
    """Copies the packages below src/ out of an archive."""
    with urllib.request.urlopen(url, timeout=60) as answer:
        archive = zipfile.ZipFile(io.BytesIO(checked(answer.read(), url, SOURCES[url])))
    for name in archive.namelist():
        _, _, inside = name.partition("/src/")
        if not inside or name.endswith("/") or ".." in Path(inside).parts:
            continue
        path = folder / inside
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(archive.read(name))


def main():
    home = Path(sys.argv[1]).expanduser() if sys.argv[1:] else FOLDER / "voice"
    if len(str(home)) > 90:
        raise SystemExit("The voice needs a folder with a shorter path, eSpeak cannot open long ones.")
    for name, (url, digest) in FILES.items():
        fetch(url, home / "models" / name, digest)
    python = home / "venv/bin/python"
    if not python.exists():
        subprocess.run([fitting(), "-m", "venv", home / "venv"], check=True)
    subprocess.run([python, "-m", "pip", "install", "--quiet", "--disable-pip-version-check", *PACKAGES], check=True)
    for url in SOURCES:
        unpack(url, home / "packages")
    (home / "ready").touch()
    print("The voice is ready in", home)


if __name__ == "__main__":
    main()
