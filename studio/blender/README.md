# Pose Ringo and Olive

```sh
blender --background --python studio/blender/panda.py -- --out ringo.png --set head_yaw=20 mouth_open=0.5
blender --background --python studio/blender/owl.py -- --poses poses.json --out frames/
```

`poses.json` holds one entry for each picture: `{"name": {"parameter": value}}`. Pictures are 648 x 702, three times the size that the dial shows.

| Option | Meaning |
| --- | --- |
| `--only a b` | render only these poses from the file |
| `--samples` | default 128; 40 is enough for tests |
| `--scale` | multiple of the final cell, default 3 |
| `--density` | share of the hair, 0 to 1 |
| `--clay` | no hair, for checking shapes |
| `--portrait SIZE` | square picture instead of a cell |
| `--zoom X Z HEIGHT` | close-up around a point, together with `--portrait` |
| `--anatomy FILE` | also write the measurements of every pose |
| `--dry` | measure only |

The first run grows the fur, which takes a while, and keeps it in `.cache`.

## Parameters

Sides are the character's own: `_l` is on the right of the picture. Angles are in degrees. Every parameter is optional.

| Parameter | Range | Effect |
| --- | --- | --- |
| `head_yaw`, `head_pitch`, `head_tilt` | about ±75, ±32, ±15 | right / up / right side down when positive |
| `head_in` | 0 to 0.06 | pulls the head into the shoulders |
| `lid_l`, `lid_r` | -0.5 to 1 | 1 closed, 0 open, below 0 wide awake |
| `lid_arc` | -1 to 1 | shape of closed eyes: -1 asleep, 1 laughing |
| `lid_lift`, `lid_tilt` | 0 to 1, -1 to 1 | lower lid up; outer corner of the upper lid down |
| `brow_l`, `brow_r`, `brow_angle` | -1 to 1 | brow height; -1 stern, 1 worried |
| `gaze_x`, `gaze_y`, `pupil` | -1 to 1 | right, up, larger pupil |
| `mouth_open`, `mouth_smile`, `mouth_wide` | 0 to 1, -1 to 1, -1 to 1 | -1 for `mouth_wide` gives a round O for yawning |
| `cheek`, `blush` | 0 to 1 | cheeks up; cheeks glow |
| `ear_l`, `ear_r` | -1 to 1 | folded down to perked; ear tufts on the owl |
| `ear_turn_l`, `ear_turn_r` | about ±40 | swivel |
| `arm_*_raise`, `arm_*_fwd` | -20 to 60, -60 to 90 | sideways, forward; wings on the owl |
| `arm_*_elbow_raise`, `arm_*_elbow_fwd`, `arm_*_twist` | | added below the elbow; turns the palm |
| `arm_*_to`, `arm_*_reach` | name, 0 to 1 | moves the hand to `mouth`, `cheek`, `eyes`, `ear`, `chest`, `belly`, `up`, `wave` or `side` |
| `arm_*_x`, `arm_*_y`, `arm_*_z` | about ±0.3 | shifts that place: away from the middle, back, up |
| `arm_*_big` | 0 to 0.5 | larger hand, for covering the eyes |
| `arm_*_spread` | 0 to 1 | the owl's flight feathers fan out |
| `leg_*_swing`, `leg_*_out`, `leg_*_lift`, `leg_*_foot` | ±55, 0 to 30, 0 to 1, ±30 | forward, sideways, foot up, foot pitch |
| `body_yaw`, `body_lean`, `body_bend` | any, ±15, ±18 | turn, lean to the side, bend forward |
| `hips` | -1 to 1 | weight on one leg, the feet stay |
| `crouch`, `sit` | 0 to 1 | the owl settles over its feet for `sit` |
| `hop` | 0 to 0.2 | height above the ground |
| `squash` | -0.1 to 0.2 | flatter when positive |
| `breath` | 0 to 1 | chest swells |
| `curl` | 0 or 1 | the panda lies curled up, chin on its tail |
| `fluff` | 0 to 1.2 | the owl puffs up its plumage |
| `tail` | 0 or 1 | 0 hides the panda's tail, for use with the ring |
| `tail_side`, `tail_sway`, `tail_curl` | -1 to 1 | 0 for `tail_side` puts the tail behind the body, as needed for running |
| `tail_drop` | 0 to 1 | the tail sinks to the ground |

Legs stretch and the hips rise as `leg_*_swing` grows, otherwise the short legs would stay under the belly.

Use the hand targets for raised arms. They bend a real elbow, and the hand keeps its size however far it reaches.
With angles alone the short arms disappear behind the cheeks.

## Room for improvement

- The round mouth of the owl (76) is a narrow, open beak. It reads less clearly than the panda's.
- The clasped paws of the panda (39 to 44) are dark brown on russet, with little contrast.
- When the panda runs, half of the near arm sinks into the fur as it swings back.
- There are no pictures for braking or turning around.
