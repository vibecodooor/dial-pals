# Credits

The [MIT license](../LICENSE) covers the code and the characters Ringo and Olive. Other people's work keeps its own terms.

| What | Where | Terms |
| --- | --- | --- |
| [Dial Kit](https://github.com/mikebrits/dial-kit) by mikebrits: display, touch, knob and motor of the board | `firmware/board.cpp`, `board.h` | [MIT](dial-kit.txt) |
| [ESPHome](https://github.com/esphome/esphome): start-up sequence of the panel | `firmware/panel.h` | [MIT](esphome.txt) |
| [Inter](https://github.com/rsms/inter): the letters on the dial | `firmware/src/fonts.h` | [SIL Open Font License 1.1](inter-OFL.txt) |

These are fetched when you need them and are not part of this repository:

| What | Used for | Terms |
| --- | --- | --- |
| [Arduino-ESP32](https://github.com/espressif/arduino-esp32) | the program on the dial | LGPL 2.1 |
| [Arduino GFX](https://github.com/moononournation/Arduino_GFX) | starting the panel | BSD |
| [pySerial](https://github.com/pyserial/pyserial) | the USB cable | BSD |
| [NumPy](https://github.com/numpy/numpy/blob/main/LICENSE.txt) | pictures and voice samples | BSD 3-Clause |
| [Pillow](https://github.com/python-pillow/Pillow/blob/main/LICENSE) | drawing and packing pictures | MIT-CMU |
| [Tiny Voca German](https://github.com/marselnenaj/tiny-voca-de), [Tiny Voca](https://huggingface.co/n4ze3m/tiny-voca), [Dizione](https://github.com/n4ze3m/dizione) | the voice | Apache 2.0 |
| [ONNX Runtime](https://github.com/microsoft/onnxruntime/blob/main/LICENSE) | running the voice models | MIT |
| [CMUdict](https://huggingface.co/n4ze3m/tiny-voca/blob/5fe06641d0afecb3c04bc9faca2cf64d9b2b1600/phonemizer/LICENSE.cmudict) | English pronunciation | BSD 2-Clause |
| [homograph-data](https://huggingface.co/n4ze3m/tiny-voca/blob/5fe06641d0afecb3c04bc9faca2cf64d9b2b1600/phonemizer/LICENSE.homograph-data) | words with several pronunciations | Apache 2.0 |
| [espeakng-loader](https://github.com/thewh1teagle/espeakng-loader/blob/main/LICENSE) | loading eSpeak NG | MIT |
| [eSpeak NG](https://github.com/espeak-ng/espeak-ng) | pronunciation for the voice | GPL 3.0 |
