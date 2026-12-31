# Devlog

Kronologisk log over porteringen, fase for fase.

## Faseoversigt

| Fase | Indhold | Status |
|---|---|---|
| 0 | Toolchain og referenceanalyse | Færdig |
| 1 | Workspace og core engine | Færdig |
| 2 | Input og klassisk ASCII | Færdig |
| 3 | 2D AMoria-fliser og sprites | Færdig |
| 4 | 3D-renderer og Bloodshot-eksport | Færdig |
| 5 | Integration og test | Færdig |

## Fase 0: Toolchain og referenceanalyse

Dato: 30. december 2026.

- Installerede Blood 0.0.28 (`#de7e0ab5`) i `~/.blood`; C-compileren er clang 21.1.8.
- Klonede `umoria`, `blood`, `bloodshot`, `bloodstone` og `blood-graphics` til `.refs/`.
- Målte UMorias `src/` til 31.755 linjer.
- X11-, GL- og GLX-headers fandtes; Wayland, FreeType og HarfBuzz manglede.

## Fase 1: Workspace og core engine

Dato: 30. december 2026.

- Oprettede `workspace.blood` med syv pakker.
- Datamodel: `Player`, `Dungeon`, `Monster`, `Item`, `Store`, `Action` og `GameState`.
- RNG med tilstanden i ét `u64` og UMorias normalfordelingstabel.
- Data: 279 monstre og 215 angreb, 420 genstande, 8 racer, 6 klasser, 62 formularer, 6 butikker og 18 ejere.
- LOS, klassisk og `CavernBsp`-generering, kamp, monster-AI, magi, butikker, `step` og save/load.

## Fase 2: Input og klassisk ASCII

Dato: 30. december 2026.

- `input`: ClassicVi, ArrowsNumpad, Wasd3D, mus, modale vinduer og F1-F5.
- `render_ascii`: 80×24 UMoria-layout til ANSI-terminal og 8×8 RGBA-raster.

## Fase 3: 2D AMoria-fliser og sprites

Dato: 30. december 2026.

- Genererede sprite-atlaser for terræn, figurer og items og bagte dem til 64×64-fliser.
- `render_2d`: fliser, ikoner, minimap, HUD og mus-til-flise.

## Fase 4: 3D-renderer og Bloodshot-eksport

Dato: 30. december 2026.

- Analyserede Bloodshot og valgte en egen realtidsrenderer plus eksport.
- `render_3d`: førstepersons-raycaster og eksport af `.blood`, `.obj` og `.mtl`.
- Eksporten blev verificeret med Bloodshots CPU path-tracer (midlertidigt patchet til 0.0.28).

## Fase 5: Integration og test

Dato: 30.-31. december 2026.

- `window_linux`: X11/GLX med XImage-fallback, testet med ASan/UBSan på Xvfb, samt PNG/PPM-eksport.
- `app`: CLI-flag, skærmskift, save/load og tastoversættelse.
- Rettede dobbelttalt AC i 3D-HUD'en og tegnsætning på dansk tastatur.
- Byggede den native binær `umoria_app` (ca. 1,2 MB) med symlink `umoria-blood`.

### Slutresultat

`BLOOD_CC=clang-21 blood check` er uden fejl, og 190 af 190 tests passerer, ingen sprunget over.

| Pakke | Område | Tests |
|---|---|---|
| `core` | RNG | 14 |
| `core` | Monstre og angreb | 12 |
| `core` | Genstande, racer, klasser, magi og butikker (data) | 18 |
| `core` | LOS og verdensgenerering | 10 |
| `core` | Kamp og monster-AI | 34 |
| `core` | Magi og butikker | 13 |
| `core` | Spilmotor og save/load | 18 |
| `input` | Taster, mus og modale vinduer | 15 |
| `render_ascii` | Layout og rasterisering | 7 |
| `render_2d` | Fliser, HUD, minimap og mus | 19 |
| `render_3d` | Raycaster og eksport | 15 |
| `window_linux` | Vindue og billedfiler | 5 |
| `app` | CLI, skærme, save/load og taster | 10 |
| **I alt** | | **190** |
