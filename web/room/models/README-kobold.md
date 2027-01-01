# Copper Gulch kobold

An original dungeon creature with rust-colored skin, swept ears, broad talons, a dyed waist wrap, and a flaked bronze knife. The Blender script generates the asset from geometry and vertex colors. There are no texture files or external modeling dependencies.

## Make the kobold

Run these commands from this folder. Blender 4.2.21 writes `kobold.glb` and nine PNGs in `renders/`. Add `-- --no-renders` to export the GLB alone.

```sh
blender -b -t 10 --python-exit-code 1 --python build_humanoid.py
CHROMIUM="$HOME/.cache/ms-playwright/chromium_headless_shell-1223/chrome-headless-shell-linux64/chrome-headless-shell" node verify.cjs
```

The verifier uses the local Playwright and three.js packages in `node_modules`. Set `CHROMIUM` to the path of a compatible installed executable if it differs. It checks the GLB's joint names, skin and color attributes, triangle and material budgets, and clip names. It loads the GLB using three.js in Chromium, checks for blended weights, and renders sampled animation frames and checks for joint motion.

## Make a new character

Copy `example.json` to a new JSON file in this folder. Change `name` first so the build writes a new GLB. Edit one or two proportions at a time and render the result. Unspecified fields use the kobold defaults. JSON requires double quotes around keys and strings, and lowercase `true` and `false`. Keep your first build within the suggested adjustment ranges. These are starting ranges for individual controls. Inspect combined changes, especially the shoulder and neck connections and the clothing during poses.

| Key | Default | What to change |
| --- | --- | --- |
| `name` | `"kobold"` | GLB filename stem. Use letters, numbers, hyphens or underscores. Non-default names render to `renders-NAME/`. |
| `leg` | `1.0` | Scales the height of the waist and knee above the ankle. Try 0.9–1.35. |
| `torso` | `1.0` | Scales the waist-to-neck height. Try 0.9–1.2. |
| `arm` | `1.0` | Scales reach from shoulder to fist. Try 0.9–1.18. |
| `width` | `1.0` | Scales the stance, shoulder span, torso width and arm offset. Try 0.95–1.15. |
| `bulk` | `1.0` | Scales the thickness of the torso and limbs. Try 0.95–1.15. |
| `head_scale` | `1.0` | Scales the head and its features around the neck. Try 0.85–1.1. |
| `hunch` | `0.19` | Moves the neck forward in Blender units. Try 0.08 for an upright posture or 0.21 for more forward lean. |
| `head` | `"snout"` | Use `"snout"` for a muzzle with visible fangs or `"flat"` for a jaw and nose with round pupils. |
| `ears` | `1.0` | Controls the sweep and length of the pointed ears. Use 0 to omit them or 0.3–1.1 to show them. |
| `tail` | `1.0` | Controls length past the tail root. Use 0 to omit the tail and its two bones or 0.5–1.15 to show it. |
| `claws` | `true` | Use `false` to omit the foot talons. |
| `clothes` | `true` | Use `false` to omit the painted wrap, skinned apron and clasp. |
| `weapon` | `true` | Use `false` to omit the right-hand knife. The attack still plays. |
| `skin` | `"a55238"` | Main skin color. All colors are six sRGB hex digits without a leading hash. |
| `underside` | `"e8a869"` | Throat, chest and lower muzzle tint. |
| `ear_color` | `"6a302f"` | Ear interior and, on the snout preset, mouth line and tail markings. |
| `cloth` | `"246360"` | Wrap and apron color. |
| `leather` | `"40332e"` | Waistband and knife grip color. |
| `horn` | `"f5cf93"` | Talon, fang and clasp color. |
| `blade` | `"96b7b3"` | Knife blade color. |
| `iris` | `"ffcb51"` | Eye iris color. |

If Blender reports a disconnected or nonmanifold union, return the last proportion you changed toward its default and rebuild. The script checks that the welded body is a single connected manifold before export.

### Worked example

`example.json` builds an upright gate warden. It selects a flat face, uses smaller head proportions, makes the legs and torso longer, brings the neck back, and removes pointed ears, tail and claws. Its muted blue clothing and green eyes use the same material budget.

```sh
blender -b -t 10 --python-exit-code 1 --python build_humanoid.py -- --config example.json
CHROMIUM="$HOME/.cache/ms-playwright/chromium_headless_shell-1223/chrome-headless-shell-linux64/chrome-headless-shell" node verify.cjs gate-warden.glb
```

Open `renders-gate-warden/game.png` and `attack2.png`. For a goblin variant, start with the example, shorten `leg` toward 0.95, enable `ears` at 0.6, and choose a new `skin`. Rerun after changing `name`.

## Rig and playback

The skin is one voxel-unioned surface with normalized weights over up to four joints per vertex. Eyes, fangs, clasp, talons and knife follow their attachment bones. The apron follows the hips. Flat normals retain the polygon facets after skinning.

The core hierarchy and names match the skeleton reference. Hips drive chest and thighs, chest drives skull and arms, and the limb chains end in hands or feet. The kobold adds `tailBase` and `tailTip` under hips. All Blender edit bones point along +Y. The model faces −Y in Blender and +Z in glTF.

The in-place actions are `idle` (64 frames), `walk` (24 frames) and `attack` (32 frames), sampled at 24 fps. The poses are keyed for this body. Advance at game speed using the walk clip and use one-shot playback for attack, with impact around frame 18 (0.75 seconds). Feet are FK animated and can slide with a mismatched movement speed. The render set shows idle from five angles, two walk poses, and attack wind-up and impact.
