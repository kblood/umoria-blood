# Udfordringer og løsninger

Hver post beskriver problemet, løsningen og det, vi lærte undervejs. Alle punkter er løst.

## 1. Pre-alpha toolchain og clang-21

**Problem.** Blood 0.0.28 er pre-alpha uden bagudkompatibilitet og skal bruge en ekstern Clang (16 eller nyere) til at bygge native kode.

**Løsning.** Toolchainen ligger i `~/.blood` (compiler og `std-store`), og Blood peges på Clang 21:

```sh
export PATH="$HOME/.blood/bin:$PATH"
export BLOOD_CC=clang-21
blood --version   # blood 0.0.28
clang-21 --version
```

**Læring.** Versionen låses i projektet, og sproget slås op lokalt (`blood guide`, `.refs/blood`) i stedet for efter hukommelsen.

## 2. `pkg/ui` kræver biblioteker, vi ikke har

**Problem.** Bloods Linux-backend i `pkg/ui` kræver `wgpu-native` v29 og udviklingspakker til bl.a. Wayland, FreeType og HarfBuzz. Kun X11-, GL- og GLX-headers var installeret.

**Løsning.** Et lille eget værtslag i `window_linux` (`x11_host.c` via Bloods FFI) med X11/GLX. Renderers producerer rene pixelbuffere og kan testes uden vindue. Terminalvisningen kræver slet ikke X11.

## 3. Ingen `dyn` og ingen `import`

**Problem.** Udskiftelige renderers løses i mange sprog med trait objects, som Blood ikke har. Navne findes via `namespace`, ikke `import`.

**Løsning.** Separate pakker, datakontrakterne `Action` og `GameState`, og enums til visning, generator og styring:

```blood
pub enum RenderMode { Ascii, Tiles2D, FirstPerson3D }
pub enum ControlScheme { ClassicVi, ArrowsNumpad, Wasd3D }
```

## 4. Fra global mutable C++ til en ren kerne

**Problem.** UMorias ca. 31.700 linjer C++ deler tilstand gennem globale `py`, `dg`, `game` og `monsters`, og logik, input og tegning er flettet sammen.

**Løsning.** Al tilstand samles i `GameState`, kernen får `caps: []`, og blokerende spørgsmål bliver til skærmtilstande, som venter på næste `Action`.

**Kendt afvigelse.** Talstrømmen er `std.rand.seeded`, ikke UMorias Lehmer-generator. Samme seed giver derfor ikke originalens dungeon.

## 5. Capabilities og FFI i et workspace

**Problem.** Blood kræver, at adgang til værten erklæres pakke for pakke, og native kode skal tillades eksplicit.

**Løsning.** `umoria_window` erklærer `.Fs`, `.Stdio` og `.Env`, og `app` afhænger af den med `allow_ffi: true`. `umoria_app` har desuden `.Tty` til rå terminal-input. De øvrige fem pakker kører med `caps: []`.

```blood
Dep { name: "umoria_window", allow_ffi: true, caps: [.Fs, .Stdio, .Env] }
```

## 6. Dansk tastatur og skiftet tegnsætning

**Problem.** Vinduet leverer det allerede tastede tegn. På dansk tastatur kræver fx `/` og `=` Shift (og `#` gør det på alle layouts), så et ekstra `shift`-flag kunne mappe tasten forkert.

**Løsning.** `app/keys.blood` ignorerer `shift` for tegnsætning og beholder det for bogstaver, tal og specialtaster som piletaster.

## 7. NVIDIA EGL og headless test på Xvfb

**Problem.** Maskinens NVIDIA EGL-opsætning passede ikke til en virtuel Xvfb-skærm.

**Løsning.** Xvfb-testene kørte med Mesas software-GLX (`LIBGL_ALWAYS_SOFTWARE=1`). `umoria_window` falder desuden automatisk tilbage til XImage uden OpenGL, og det kan tvinges med `UMORIA_WIN_NO_GL=1`.

## 8. Dobbelttalt AC i 3D-HUD'en

**Problem.** En sammenligning af skærmbilleder på tværs af visningerne viste AC 7 i 3D, men AC 6 i ASCII og 2D.

**Løsning.** HUD'en viser nu `p.display_ac` direkte uden at lægge `display_to_ac` til igen.

**Læring.** Samme tilstand vist i tre renderers er en effektiv test i sig selv.

## 9. Bloodshot og realtid

**Problem.** Bloodshot targeter Blood 0.0.23 og er en offline path-tracer på ca. 530.000 linjer, som kræver Wayland, `wgpu-native`, FFmpeg m.m.

**Løsning.** En hurtig realtidsrenderer i ren Blood (150+ FPS ved 960×600) plus en ægte Bloodshot-eksport af `.blood`, `.obj` og `.mtl`. Spillet har ingen build-afhængighed af Bloodshot.

**Verifikation.** De eksporterede scener blev renderet med Bloodshots CPU path-tracer, midlertidigt patchet til 0.0.28:

| Før | Efter |
|---|---|
| `ui.motion.*` | `motion.*` |
| `ui.srgb_u8_to_linear` | `color.from_srgb_u8` |
| `ui.sat_add_u64` | `std.u64.saturating_add` |
