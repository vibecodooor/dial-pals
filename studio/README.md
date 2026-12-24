# Make a character

A character is one folder with 88 pictures, a table of points and a wardrobe. `dial.py pack` turns it into one file for the dial.

```sh
python3 dial.py pack ringo                         # studio/characters/ringo.json -> cast/ringo.cast
python3 dial.py preview --cast ringo               # meet the result
```

## Draw Ringo and Olive

Both are built entirely by the scripts in `blender/`, down to every hair. No models or textures are loaded.

```sh
BLENDER=/path/to/blender python3 dial.py draw      # Blender 5.3, about ten minutes
```

The pictures land in `build/cast`. A single pose takes a few seconds:

```sh
blender --background --python studio/blender/panda.py -- --out ringo.png --set head_yaw=20 mouth_open=0.5 arm_l_to=wave arm_l_reach=1
```

`blender/make_poses.py` holds the acting of all 88 poses. [blender/README.md](blender/README.md) lists everything that can be moved. For a new animal, start with a copy of `owl.py`, the simpler one.

## Bring your own drawings

Any tool will do, as long as the pictures follow these rules.

**Pictures** `00.png` to `87.png`, 216 x 234 pixels with transparency. The feet stand on the same row in every standing pose. Nothing touches the edge.

| Numbers | Pose |
| --- | --- |
| 0, 1, 2, 77 | rest: eyes open, half closed, closed, a quarter closed |
| 3, 4, 5 | breath: a little lower, lower still, back up |
| 6 to 13, 14 to 21 | run to the right, run to the left, eight even steps each |
| 22 to 25 | wave: ready, up, up and tilted, down |
| 26 to 30 | jump for joy: crouch, arms up, highest point, arms out, landed |
| 31 to 38 | sorrow, 35 is the deepest point |
| 39 to 44 | asking |
| 45 to 50 | thinking, hand at the chin |
| 52, 53 | head tilted to the left, to the right |
| 54, 55 | content, eyes closed |
| 57 to 72 | the head looks around in a circle, in steps of 22.5 degrees: 57 up, 61 right, 65 down, 69 left |
| 73 to 76 | speech: mouth a little open, half open, wide open, round |
| 78, 79 | asleep, breathed out and in |
| 80, 81 | listening |
| 82, 83 | shy, peeking |
| 84, 85 | dancing |
| 86, 87 | roaring with laughter, in love |

51 and 56 are never shown. Poses 0 to 2 and 52 to 77 share one body, so that only the head moves.

**`anatomy.json`** is a list with one object for each picture, in pixels from the top left:

| Name | Meaning |
| --- | --- |
| `crown`, `chin` | top of the head and chin |
| `up` | direction from the chin to the crown |
| `hat` | middle of a brim, and the width of the head there |
| `earL`, `earR` | `root`, `tip` and `width`, or `null` when hidden |
| `handL`, `handR`, `mouth` | position, or `null` when hidden |
| `tail` | `root` and `tip`, or `null` |
| `feet` | two points |
| `yaw` | how far the head is turned, in degrees, right is positive |

L and R mean left and right in the picture.

**The wardrobe** is a folder with hats, bobbles, three little helpers and `props.json`. The one from `build.sh` fits any head, because hats are scaled and turned with it.

**The recipe** in `characters/` names everything. `ears` is `upright`, `hanging` or `none` and decides how they swing:

```json
{
  "id": "olive",
  "name": "Olive",
  "ears": "upright",
  "pictures": "../../build/cast/owl",
  "props": "../../build/cast/props",
  "helpers": ["chick-cream", "chick-pink", "chick-mint"]
}
```

`python3 dial.py test` then plays a day with every character in `cast/` and reports jumps.
