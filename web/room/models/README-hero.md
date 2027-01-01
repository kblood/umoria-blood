# The hero

The player's body in the 3D room: a human adventurer in a blue tunic, with a dyed wrap and belt, brown boots, brown hair, a straight sword in the right hand, and blue eyes. It is made by the same generator as the kobold (`build_humanoid.py`), with the options below. The GLB is `web/site/room/models/hero.glb`.

## Make the hero

Run these commands from this folder. Blender writes `hero.glb` here, so move it to the site afterwards. Without `--no-renders` it also writes `renders-hero/`, and you can keep those out of the repository by running from a copy.

```sh
blender -b -t 10 --python-exit-code 1 --python build_humanoid.py -- --config hero.json --no-renders
mv hero.glb ../../site/room/models/hero.glb
```

The build prints `TRIANGLES`, which should stay below 10,000 (the hero has 6,344). The build checks that the body is one connected, watertight piece.

## What the hero's options are

`hero.json` lists the hero's values. Every option not listed takes the generator's default, and the kobold defaults are in `README-kobold.md`.

| Key | Hero | Meaning |
| --- | --- | --- |
| `head` | `"flat"` | A human face: a jaw, a nose and round eyes, with no muzzle. |
| `hair` | `"2e1f16"` | A cap of hair over the crown and back of the skull. An empty string leaves the head bare. |
| `tunic` | `true` | The cloth covers the chest from the wrap to the shoulders. The arms stay bare. |
| `clothes` | `true` | The dyed wrap and its apron, with the leather belt. |
| `boots` | `"3b2a22"` | Boots on the feet and shins, up to just above the ankle. An empty string leaves the legs bare. |
| `sword` | `true` | A straight sword with a cross-guard, in place of the kobold's knife. |
| `weapon` | `true` | Whether the right hand holds a weapon at all. |
| `swing` | `1.35` | Scales how far the attack's wind-up and follow-through reach. |
| `ears`, `tail`, `claws` | `0`, `0`, `false` | None of the kobold's features. |

The colours are `skin`, `underside`, `ear_color` (the sides of the neck), `cloth` (the tunic and the wrap), `leather`, `horn`, `blade` and `iris` (the eyes), as in `README-kobold.md`.

## Clips

All five clips are in place, and the game moves the hero between squares. The clips are at 24 frames per second.

| Clip | Frames | Use |
| --- | --- | --- |
| `idle` | 64 | Standing, looping. |
| `walk` | 24, looping | A step cycle while the hero slides between squares. Its feet do not move across the floor, so a slide at a different speed can look as if the feet slide. |
| `attack` | 32, once | A swing. The blow lands near frame 18 (0.75 seconds). |
| `hit` | 12, once | A flinch when the hero is struck. It does not interrupt a swing. |
| `death` | 36, once | The body falls backwards and settles on the floor, then holds. |

The hero's facing comes from the game, not the clips. The model faces +Z in glTF, like every creature in the room.

## Limits

- The clothing is a tunic and a wrap. No armour plates are modelled.
- The hair is a cap of solid colour, with no strands.
- The clips are in place. The speed of the walk is set by the room's slide, so the feet can still slide a little.
