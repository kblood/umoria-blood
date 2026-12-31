# Arkitektur

Spillet er et Blood-workspace med syv pakker omkring en kerne uden IO.

![Pakker og dataflow](assets/architecture.svg)

## Workspace

| Mappe | Pakke | Ansvar | Capabilities | Tests |
|---|---|---|---|---|
| `core` | `umoria_core` | Tilstand, regler, data, RNG, verdensgenerering, LOS, kamp, monster-AI, magi, butikker, save/load | `[]` | 119 |
| `input` | `umoria_input` | Taster og mus til `Action` | `[]` | 15 |
| `render_ascii` | `umoria_ascii` | 80×24 UMoria-layout som ANSI-tekst og 8×8 RGBA-raster | `[]` | 7 |
| `render_2d` | `umoria_2d` | AMoria-fliser, ikoner, minimap, HUD, mus-til-flise | `[]` | 19 |
| `render_3d` | `umoria_3d` | 3D-raycaster og Bloodshot-eksport | `[]` | 15 |
| `window_linux` | `umoria_window` | X11/GLX-vindue, XImage-fallback, PNG/PPM | `.Fs`, `.Stdio`, `.Env`, FFI | 5 |
| `app` | `umoria_app` | CLI, hovedløkke, terminaltilstand, skift af delsystemer | `.Fs`, `.Stdio`, `.Env`, `.Tty` | 10 |

```blood
Workspace {
    members: ["core", "input", "render_ascii", "render_2d",
              "render_3d", "window_linux", "app"]
}
```

`core` afhænger kun af `std`. `input` og de tre renderers afhænger kun af `core`, og kun `app` kender alle pakker.

## Dataflow

```text
tast/mus -> app -> input -> Action
  -> core.step(mut GameState, Action)
  -> GameState -> renderer -> vindue/terminal
```

`GameState` ejer hele spillet, inklusive beskeder og de aktuelle valg af delsystemer. `step` returnerer `false`, når der intet er at tegne igen.

```blood
// Signatur og valg fra core
pub fn step(mut gs: GameState, action: Action) -> bool

pub enum WorldGenKind { ClassicMoria, CavernBsp }
pub enum RenderMode { Ascii, Tiles2D, FirstPerson3D }
pub enum ControlScheme { ClassicVi, ArrowsNumpad, Wasd3D }
```

`Action.Save` gør intet i kernen: værten henter teksten med `serialize_save` og skriver filen.

## Fra global C++-tilstand til GameState

UMoria deler tilstand gennem globale objekter, og spillogik kalder direkte ind i UI-koden.

| C++ (global) | Blood | Gevinst |
|---|---|---|
| `py` | `GameState.player` | Ændringer kræver `mut` og ses i signaturen |
| `dg` | `GameState.dungeon` | Generering kan testes isoleret |
| `monsters` | `GameState.monsters` | Ingen skjult global liste |
| `game_objects` | `GameState.items` | Eksplicit ejerskab |
| `rnd_seed` | `GameState.rng` | Seed styres i tests og save |
| `messages` | `GameState.messages` | Kernen kender ikke skærmen |

Klassisk generering bruger UMorias dimensioner: by på 22×66 og dungeon på 66×198.

## Udskiftning uden `dyn`

Blood har ingen `dyn` trait objects, så valgene er data: `RenderMode`, `WorldGenKind` og `ControlScheme` er enums, som matches udtømmende. Alle tre kan skiftes, mens spillet kører. Værtsnære ting, som vinduet, kobles på ved roden med `provide { umoria_window.X11Host }`.

Blood har heller ingen `import`: hver fil angiver sit `namespace`, og man skriver det fulde navn (`umoria_input.map_key`). Afhængigheder styres i `package.blood`.

## 3D og Bloodshot

![3D-strategi](assets/render3d.svg)

| Del | Indhold |
|---|---|
| Realtidsrenderer (ren Blood) | Teksturerede vægge og døre, gulv og loft, fakkellys, fog-of-war, billboards, minimap og HUD |
| Bloodshot-eksport | `.blood`-scene samt Wavefront `.obj` og `.mtl` |

Målte tider for et 3D-billede:

| Opløsning | Tid pr. billede |
|---|---|
| 640×400 | 3 ms |
| 960×600 | 6,5 ms (150+ FPS) |
| 1920×1080 | 24 ms |

2D-visningen bruger 4-11 ms pr. billede i release.

## Assets

Tre AI-genererede atlaser, hver 256×256 med 4×4 fliser på 64×64 pixels, findes som PNG og rå RGBA: `atlas_terrain`, `atlas_entities` og `atlas_items`. Se [Galleri](gallery.md).
