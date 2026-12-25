# Dial Pals

A little character on your desk that shows what your coding agents are doing. It lives on a round knob with a touch display.

![Ringo wakes up on a round knob beside a computer, shows a question from an agent and jumps for joy. Olive gets her head stroked.](docs/trailer.webp)

The desk is drawn in Blender, and the display shows the real program. [Download the film with music](docs/trailer.mp4?raw=true) (37 seconds, 9 MB).

<p align="center">
  <img src="docs/ringo.webp" width="300" alt="Ringo the red panda thinks, jumps for joy and gets his head stroked">
  <img src="docs/olive.webp" width="300" alt="Olive the owl asks a question, gets an answer and listens to a new task">
</p>

**Ringo** is a red panda, **Olive** is an owl. They think while an agent works, wave when it needs you, and jump when it is done. They know the time of day, the season and the holidays, get tired at night and love to have their heads stroked.

Works with **Claude Code** and **Codex** through their hooks, with **T3 Code**, and with anything else that can call a script.

## Try it without a board

You need Python 3.10 or newer and a C++ compiler.

```sh
git clone https://github.com/vibecodooor/dial-pals
cd dial-pals
python3 dial.py preview
```

A browser window opens with the real program behind it. Click, stroke, turn the knob with the mouse wheel.

## Put it on a board

You need a [Waveshare ESP32-S3-Knob-Touch-LCD-1.8](https://www.waveshare.com/wiki/ESP32-S3-Knob-Touch-LCD-1.8), a USB data cable and [arduino-cli](https://arduino.github.io/arduino-cli/).

The board has two chips behind one USB-C port. If `ports` does not show an ESP32-S3, turn the plug around.

```sh
python3 dial.py setup                                  # once: Arduino core and display library
python3 dial.py ports                                  # find the port
python3 dial.py backup --port PORT factory.bin         # keep what is on the board now
python3 dial.py flash --port PORT --provision          # the first time
python3 dial.py flash --port PORT                      # later updates
```

Stop the bridge while you write to the board, and start it again afterwards. Both parts belong together, so update the board whenever you update this folder.

`--provision` replaces everything on the board. `python3 dial.py restore --port PORT factory.bin` brings the old content back.

## Connect your agents

```sh
python3 dial.py hooks claude     # add the output to ~/.claude/settings.json
python3 dial.py hooks codex      # add the output to ~/.codex/hooks.json
python3 dial.py bridge           # keep this running
```

[bridge/README.md](bridge/README.md) explains the settings, T3 Code, dictation, the voice and how to connect other programs.

## What you can do

Once the dial knows the time, it keeps its own clock while it has power. Your pal settles down at 22:30 and wakes at 07:00, even if the computer is asleep. During the day your pal eats, plays and takes short naps. The morning greeting waits for you.

| On the dial | What happens |
| --- | --- |
| Turn the knob | go through your chats, or through the answers on a page |
| Stroke the head | purring, hearts, a bit of vibration |
| Tap the belly, an ear or the head | giggling, a twitch, a little fright |
| Tap a little chick | it is a helper that your agent has sent off, and it tells you what it is doing |
| Tap beside the character | opens the chat on the computer, or shows its last answer |
| Press long beside the character | the other one moves in |
| Tap the microphone | it listens. Tap again to stop, or just pause |
| Tap the yellow button on a page | gives that answer |
| Swipe a page away | closes it |

![A day with Olive in ten pictures](docs/scenes.png)

## Your own character

![Ringo the red panda and Olive the owl wave](docs/pals.jpg)

A character is 88 drawings and a table of points such as the top of the head and the tips of the ears. The program takes care of the rest: breathing, wagging, looking around, hats, shadows and every reaction. [studio/README.md](studio/README.md) shows how to make one, with Blender or with any other tool.

## How fast it is

Measured on the board over the cable, with the character built into the program:

| Scene | Ringo | Olive |
| --- | --- | --- |
| standing | 46 pictures a second | 49 |
| at work | 42 | 46 |
| at work, with snow, a hat and two chicks | 33 | 37 |
| a page of glass opens | 32 | 34 |

It draws straight into memory without a graphics library. Both cores share the work, and only the parts that changed go to the display. When the light or the season changes, the new land is painted in the background and fades in over a few seconds, so the character never stands still for it.

## Good to know

- The program was tested on one board, with one character built in (`python3 dial.py build --cast ringo`). `flash` puts both characters into the data area. That part ran in the preview, not on a board yet, so make a backup first.
- The knob has no speaker. The voice comes out of your computer or a Bluetooth speaker connected to it.
- The bridge runs on macOS. The tests also pass on Linux, but nobody has connected a dial there yet. Your presence at the computer is only noticed on macOS.
- The dial talks to your computer over the cable only, Wi-Fi and Bluetooth stay off. Your words and the answers go to the agent or the command you chose, and to nobody else. The voice runs on your computer.
- The hooks were tried with real Claude Code sessions. For Codex they follow its documentation and still wait for a real session.

## Development

```sh
python3 dial.py test
```

Two programs replay thousands of moments, including a night without the computer. They check that the display matches a fresh drawing and that nobody jumps. The other tests cover the bridge.

| Folder | Content |
| --- | --- |
| `firmware/` | the program on the dial |
| `bridge/` | the program on the computer |
| `preview/` | the dial in a browser, pictures and films |
| `studio/` | the characters, their Blender scripts and the packer |
| `cast/` | the finished characters |

## Credits

Display, touch and knob are based on [Dial Kit](https://github.com/mikebrits/dial-kit) by mikebrits. [All credits and licenses](licenses/README.md). Code and characters are under the [MIT license](LICENSE).
