# umoria-blood

UMoria 5.7.15 porteret til Blood 0.0.28 med fire udskiftelige visninger (ASCII, 2D-fliser, 3D og brættet), to banegeneratorer og tre tastaturlayouts.

Kræver Linux x86_64, Blood 0.0.28, clang-21 samt X11- og OpenGL-udviklingsfiler.

## Byg og test

```sh
export PATH="$HOME/.blood/bin:$PATH"
export BLOOD_CC=clang-21
blood check
blood test                                  # 258 tests
blood build umoria_app.main -o ./umoria_app
ln -sf umoria_app umoria-blood
```

## Kør

Kør fra projektets rod, så `assets/` findes (ellers brug `--assets DIR`).

```sh
./umoria-blood --mode ascii   # klassisk ASCII i vindue
./umoria-blood --mode 2d      # 2D AMoria-fliser (standard)
./umoria-blood --mode 3d      # 3D førsteperson
./umoria-blood --mode board   # brættet: 3D-ophøjet ovenfra, kameraet følger heltens felt
./umoria-blood --mode tui     # ren terminal, fx over SSH
```

I vinduet: `F1`/`F2`/`F3` vælger visning, `F7` vælger brættet, `F5` skifter cyklisk (ASCII, 2D, 3D, brættet), `F4` skifter taster, `F6` slår auto-tilstand til og fra (en bot spiller din egen figur, og `F6` giver styringen tilbage), `F8` slår realtid til og fra (uret flytter tiden, og menuer sætter den på pause), `Ctrl+G` skifter banegenerator, `Ctrl+S` gemmer, `?` viser hjælp.

På web findes de samme funktioner som knapperne **Auto** og **Real time** i menulinjen og som "Auto mode" og "Real time" i hjulmenuen. Auto-tilstanden stopper selv og siger hvorfor, når figuren er i fare. Se [docs/demo-mode.md](docs/demo-mode.md) og [docs/realtime.md](docs/realtime.md). Musen og berøring dækker en del af spillet, men ikke alt. Se [docs/touch-ui.md](docs/touch-ui.md).

Standardtasterne er *Modern*: WASD eller piletaster bevæger, i 3D går og drejer de i forhold til blikretningen (Q/E drejer). `Space` eller `Enter` udfører den første handling i listen (trappe, samle op, dør, butik; ellers søg og hvil). `I`, `C` og `Tab` viser beholdning og udstyr. Gamle tastevalg findes stadig med `F4` og `--controls vi|arrows|wasd`.

På brættet (`F7`) gælder bevægelsestasterne i forhold til skærmen: Op går altid væk fra kameraet. `Q`/`E` drejer kameraet i 90°-trin, `+`/`-` eller musehjulet zoomer, og et klik på et nabofelt går dertil. Hold musen over et felt for at fremhæve det. Se [docs/board-mode.md](docs/board-mode.md).

## Eksportér til Bloodshot

```sh
./umoria-blood --export-bloodshot exports --depth 1 --seed 42
```

## Dokumentation

Åbn [docs/html/index.html](docs/html/index.html). Byg den igen med `python3 docs/build_html.py`. Demo-tilstanden er beskrevet i [docs/demo-mode.md](docs/demo-mode.md).

## Licens

GPL-3.0-or-later, se [LICENSE](LICENSE). UMoria: Copyright (c) 1981-86 Robert A. Koeneke, 1987-94 James E. Wilson.
