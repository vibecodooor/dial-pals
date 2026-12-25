# The bridge between the dial and your computer

`python3 dial.py bridge` finds the dial on any USB port, shows what your agents do and brings your answers back. It keeps running when you unplug the dial.

The bridge sets the clock again after the computer wakes. On macOS, the pages with questions and replies wait when nobody has used the computer or the dial for 15 minutes. By day your pal keeps waving until you come back. It wakes up at 07:00 on its own and greets you on your first visit.

## Claude Code and Codex

```sh
python3 dial.py hooks claude
python3 dial.py hooks codex
```

Each command prints a block of JSON. Merge it into `~/.claude/settings.json` or `~/.codex/hooks.json`. Codex asks you to trust new hooks the first time. Print the block again after you moved this folder.

From then on, every chat leaves a small file in `~/.config/dialpals/agents` whenever its state changes. The file holds the name of the folder it works in and, at the end, its last answer. Only your user can read it, and it goes away when the chat ends. If a chat ends without a word, the bridge removes its file after four hours.

## Any other program

```sh
python3 bridge/hook.py set Backup work "Photos of 2026"
python3 bridge/hook.py set Backup done "Photos of 2026"
python3 bridge/hook.py set Backup gone
```

The states are `work`, `ask`, `done`, `error`, `idle` and `gone`.

## Settings

Everything is optional. The file is `~/.config/dialpals/config.json`:

```json
{
  "name": "Kim",
  "language": "en",
  "place": [52.5, 13.4],
  "quiet": ["22:30-07:00"],
  "command": ["claude", "-p", "--continue"],
  "project": "~/notes"
}
```

| Setting | Meaning |
| --- | --- |
| `name` | what the character calls you |
| `language` | `en` or `de` |
| `place` | latitude and longitude, for sunrise and sunset. Without it, the middle of your time zone counts |
| `quiet` | times without vibration and without a voice that starts by itself |
| `source` | `hooks`, or `t3` for T3 Code |
| `command` | gets what you say to the character as its input. What it prints appears on the dial. It may take up to 30 minutes and shows up as a chat at work until then |
| `project` | the folder in which that command runs |
| `recognizer` | turns a recording into text, see below |
| `voice` | the folder of the voice, if you keep it somewhere else |
| `player` | plays a WAV file. Without it, the player of your system is used |
| `t3` | options for new T3 chats, such as `{"provider": "codex"}` |

## Dictation

The dial records, a program of your choice turns the recording into text. `{wav}` stands for the recording, 16 kHz mono. With [whisper.cpp](https://github.com/ggml-org/whisper.cpp):

```json
{ "recognizer": ["whisper-cli", "-m", "~/models/ggml-large-v3-turbo.bin", "-l", "auto", "-nt", "-np", "-f", "{wav}"] }
```

The bridge listens again every 0.6 seconds while you speak, so that the words appear as you say them. The program should need less than half a second for ten seconds of speech. After a pause of 2.4 seconds the recording ends by itself. Nothing is sent before you tap. A page with your words closes after a minute, and then they are on the clipboard.

## The voice

The voice needs Python 3.10 to 3.14. You can install it alongside a newer Python.

```sh
python3 dial.py voice
```

This fetches [Tiny Voca](https://github.com/marselnenaj/tiny-voca-de), a voice for German and English that runs on the processor, about 45 MB. Tap the character on an open page and it reads the text aloud, with its mouth moving along. Tap again for silence.

## T3 Code

`"source": "t3"` needs no hooks. The bridge reads T3's local database without changing it. You can open a chat on the computer, dictate into any chat, answer questions with fixed choices, and give your character a chat of its own that distributes work.

Answer on the computer if the dial cannot show the whole question or tell the choices apart. Permission requests always stay on the computer.

## Your own source

A source is a small class with one required method, `look`, that returns the chats, questions and helpers of this moment. [source.py](source.py) describes all parts, [hooks.py](hooks.py) is the shortest example.
