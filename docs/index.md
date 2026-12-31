# umoria-blood

UMoria 5.7.15 porteret til **Blood 0.0.28**: den klassiske roguelike med en modulær kerne og tre udskiftelige visninger.

> **Status 31. december 2026:** Porten er færdig og spilbar. Alle 7 pakker består `blood check`, og 223 af 223 tests passerer.

![3D-visning i en klassisk Moria-gang](screenshots/05_3d_dungeon_classic.png)

## Det kan spillet

| Delsystem | Valg | Skift fra kommandolinjen | Skift i spillet |
|---|---|---|---|
| Grafik | ASCII, 2D AMoria-fliser, 3D førsteperson, ren terminal | `--mode ascii`, `2d`, `3d`, `tui` | `F1`, `F2`, `F3`, `F5` |
| Verdensgenerering | Klassisk Moria, `CavernBsp` | `--gen classic`, `cavern` | `Ctrl+G` eller `Shift+F5` |
| Styring | Vi-taster, piletaster/numpad, WASD+QE | `--controls vi`, `arrows`, `wasd` | `F4` |

2D-visningen kan desuden styres med musen. Uden `--controls` vælges Vi-taster i ASCII og TUI, piletaster i 2D og WASD i 3D.

Indholdet omfatter 279 monstre og 215 angreb, 420 genstande, 8 racer, 6 klasser, 62 formularer og 6 butikker med 18 ejere.

![Overblik over arkitekturen](assets/architecture.svg)

## Kom i gang

### Krav

- Linux x86_64 (udviklet på Ubuntu 26.04)
- Blood 0.0.28
- Clang 21 (`BLOOD_CC=clang-21`)
- X11- og OpenGL/GLX-udviklingsfiler
- Python 3, kun til dokumentationen

### Byg og test

```sh
export PATH="$HOME/.blood/bin:$PATH"
export BLOOD_CC=clang-21
blood check
blood test
blood build umoria_app.main -o ./umoria_app   # ca. 1,2 MB native binær
ln -sf umoria_app umoria-blood
```

### Kør

```sh
./umoria-blood --mode 2d
./umoria-blood --mode 3d --gen cavern --depth 2
./umoria-blood --mode tui                      # uden X11, fx over SSH
./umoria-blood --help
```

Kør fra projektets rod, så `assets/` findes, eller angiv `--assets DIR`. Spillet gemmer i `umoria_save.txt`; brug `--save FILE` og `--load FILE` til andre filer.

### Eksport og skærmbilleder

```sh
./umoria-blood --export-bloodshot exports --depth 1 --seed 42
./umoria-blood --mode 3d --screenshot billede.png
```

Eksporten skriver `umoria_scene.blood`, `umoria_dungeon.obj` og `umoria_dungeon.mtl` til `exports/`.

### Byg dokumentationen

```sh
python3 docs/build_html.py
```

## Kendte begrænsninger

- **Samme seed giver ikke originalens dungeon.** RNG'en bygger på `std.rand.seeded`, ikke UMorias Lehmer-generator.
- **Ingen systematisk sammenligning med C++-originalen.** Testene verificerer portens egen adfærd.
- **Vinduet kræver X11** (eller XWayland). Terminalvisningen har ikke det krav.

## Referencer

| Reference | Bruges til | Commit |
|---|---|---|
| [umoria](https://github.com/dungeons-of-moria/umoria) | Spillogik og data (5.7.15) | `3bf8abc` |
| [blood](https://github.com/anomalyco/blood) | Sprog, `std` og `pkg/` | `23f2d2d` |
| [bloodshot](https://github.com/anomalyco/bloodshot) | Sceneformat og path tracing | `b3a54d1` |
| [bloodstone](https://github.com/ozekimasaki/bloodstone) | Reference for Blood-grafik | `ebfb2a4` |
| [blood-graphics](https://github.com/monikalnbo/blood-graphics) | Reference for Blood-grafik | `bd56c2c` |

## Licens

`umoria-blood` er udgivet under **GPL-3.0-or-later**, fordi det er en portering af UMoria 5.7.15 med samme licens. Licensteksten ligger i `LICENSE` i projektets rod.

- UMoria: Copyright (c) 1981-86 Robert A. Koeneke og 1987-94 James E. Wilson.
- Licenserne for øvrige referencer skal tjekkes, før kode eller assets genbruges.
