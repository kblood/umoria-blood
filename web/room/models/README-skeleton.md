# The Tollkeeper

Original faceted dungeon warrior built from procedural mesh rings, tapered tubes and extruded plates. All colours are material values. No external textures or models.

Run from this directory with Blender 4.2.21.

```sh
blender --background --python build_skeleton.py
python3 verify.py
node capture.cjs
```

The build produces skeleton.glb and nine Cycles stills under renders. The capture script uses this machine's Playwright and Chromium paths and intercepts requests locally. It writes six web-*.png screenshots. Serve the directory over HTTP and open viewer.html to play the clips. Drag to turn and press View to change elevation. The offline vendor.js bundles the locally installed three.js and GLTFLoader r186 together under the included MIT license. The game's r170 integration remains untested.

## Reusing the rig

The model stands about 3.35 Blender units high and faces -Y in Blender, +Z in glTF. Scale the whole scene root. The hips drive chest and both thighs. Chest drives skull and both arms. Each limb has three pivots. R denotes positive Blender X. All edit bones point along +Y so the scripted Euler rotations share a consistent rest basis. Keep those axes, parent relationships and names when reusing the clips.

Calling joint selects the rigid vertex group for subsequent geometry. Replace the mesh calls following each joint to make another humanoid. Move the hip, knee, ankle, shoulder, elbow and wrist points with the new proportions. Refit the weapon around handR and adjust the attack arc for its reach. For flexible skin, blend weights around joints. The scarf, fingers and jaw currently move with their parent pieces.

The 24 fps clips loop in place. Idle spans 64 frames, walk 24 and attack 32. Drive travel in game code and match speed to the stride. Use LoopOnce for combat with impact near frame 18 (0.75 seconds). Feet use keyed rotations without IK, so some sliding is possible. The ten material slots cost multiple draw calls per warrior. For crowds consider a shared palette texture and batch compatible pieces.
