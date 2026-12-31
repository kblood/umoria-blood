# Demo-tilstand

Demo-tilstanden lader en bot spille et spil, mens spilleren kigger på. Den skifter ikke spillerens eget spil.

## Sådan bruges den

| Hvor | Start | Stop |
|---|---|---|
| Vindue (ASCII, 2D, 3D) | `F6` | en vilkårlig tast |
| Terminal (`--mode tui`) | `F6` | en vilkårlig tast |
| Web | `F6`, knappen **Demo** i menulinjen, eller "Demo mode" i hjulmenuen | en vilkårlig tast, klik på lærredet, knappen **Stop demo**, "Ny spil", eller en gamepad-knap/stick-bevægelse |

`F6` var ubrugt i spillet før. Når demoen kører, vises ordet **DEMO** (et rødt mærke øverst til venstre i vindue og terminal, en tekst i web-lærredet). Tasten eller klikket, der stopper demoen, udføres ikke som en handling i spillet.

Gem-funktionen er slået fra mens demoen kører. I web returnerer `Ctrl+S` ingenting, og `localStorage` røres ikke.

## Garantier

- **Spillerens spil røres ikke.** Ved start gemmes en kopi af `GameState` (`Autoplay.saved`). Demoen spiller et nyt spil med et andet frø.
- **Ved stop gendannes spillerens spil præcis.** `autoplay_stop` sætter `gs` tilbage til kopien. En test kontrollerer, at serialiseringen er den samme før og efter.
- **Intet gemmes.** Hverken fil eller web-`localStorage`.
- **Når demo-karakteren dør**, starter botten et nyt demo-spil med næste frø. Spillerens spil påvirkes ikke.
- **Tempoet er ca. 250 ms pr. handling**, uafhængigt af billedfrekvensen (vindue og web måler tiden, og terminalen venter på tastetryk med timeout).

## Hvad botten gør

Botten vælger én handling pr. tick ud fra det, en spiller kan se eller huske. Den bruger de samme `step`-kald som spilleren. Prioriteterne er i denne rækkefølge:

1. **Drik helbredsdrik** under 40 % HP.
2. **Angrib en synlig nabo.** Er botten bange eller har under 30 % HP og ingen drik, træder den væk i stedet.
3. **Ramt af noget usynligt** (fx en klar monster): slå rundt til alle otte naboer. Det er den eneste måde at finde det på.
4. **Spis**, når sulten er under alarmgrænsen.
5. **Hold lyset tændt**: tag en ny fakkel eller fyld olie på.
6. **Saml nyttige ting op**: mad, drikke, læsefærdigheder, olie og lys.
7. **Hvil** under 70 % HP, når intet er i nærheden.
8. **Gå ned**: fra byen med det samme, senere når dybden er under karakterens niveau (eller når botten har været for længe på banen).
9. **Udforsk**: gå til nærmeste kendte flise ved siden af en ukendt flise.
10. **Søg hemmelige døre**: gå hen til kendte vægge, der ikke er dækket af en søgning, og søg fem gange pr. sted.

Botten kender kun det kort, spilleren kender. Den ser ikke monstre uden for synsfeltet og får ikke oplysninger om kortet, den ikke har set.

## Test

Testene ligger i `core/autoplay_tests.blood` og `app/app_tests.blood`:

- stop giver spillerens spil tilbage præcis
- en demo, der stoppes med det samme, lader spillerens spil være
- demoen gør intet, når den er slukket
- en ny start genstarter ikke demoen
- demoen forlader byen og går ned
- en død demo-karakter erstattes af et nyt demo-spil
- demoen bruger en handling pr. tick og passerer aldrig en tick uden spiltid (3 frø × 1500 handlinger)
- F6 starter demoen, og næste tast stopper den uden at blive udført
- F6 kommer både fra vinduet og terminalen
- DEMO-mærket tegnes i øverste venstre hjørne
- rapport over 8 frø (3000 handlinger hver), se nedenfor

Alle 223 tests består (`blood test`).

## Rapport

Kørt med `blood test -k "demo report" --show-output`, 8 frø, 3000 handlinger pr. frø, headless:

| Frø | Maks. dybde | Clvl | Dødsfald |
|---|---|---|---|
| 1 | 4 | 6 | – |
| 2 | 8 | 8 | – |
| 3 | 3 | 3 | poison på dybde 3 |
| 4 | 2 | 2 | poison på 2 og 1, Red Naga på 2 |
| 5 | 5 | 5 | – |
| 6 | 4 | 4 | Swordsman på dybde 4 |
| 7 | 4 | 6 | – |
| 8 | 6 | 6 | – |

- **Gennemsnitlig maksimal dybde: 4,5**, dybeste 8.
- **Handlinger uden spiltid: 0.** Ingen stall.
- Et langt kørsel på 15.000 handlinger (frø 11 og 12): frø 11 nåede dybde 7 og døde af sult (ingen mad fundet). Frø 12 nåede dybde 13 (clvl 11) og døde af en Black Mamba på 13; de tidligere demo-karakterer på frø 12 døde af Giant Green Fly på 7 og Giant Red Frog på 8.
- Ydelsen er ca. 0,3–0,5 ms pr. handling, så tempoet skyldes kun ventetiden.

## Svagheder

- **Ingen indkøb.** Botten køber ikke mad eller drikke, så den kan sulte (frø 11) eller dø af gift uden helbredsdrik (frø 3 og 4).
- **Rubel graves ikke igennem.** Gange, der er blokeret af rubel, er uden for botens rute.
- **Usynlige monstre** finder botten kun ved at blive ramt og slå rundt. Det koster HP første gang, og en usynlig monster kan dræbe botten, hvis den er svag nok.
- **Ingen afstandsangreb og ingen magi.** Botten bruger kun nærkamp og drikke.
- **Døre, der sidder fast**, bankes op i stedet for at åbnes.
- **Gamepad-vejen er kun testet med JavaScript-logik og et hjul i headless Chromium**, ikke med en rigtig controller.
- Den 8-frø-rapport er kørt én gang. Den er ikke en statistisk undersøgelse.

## Kode

- `core/autoplay.blood`: botten og start/stop.
- `core/autoplay_tests.blood`: kerne-testene.
- `app/main.blood`, `app/keys.blood`: F6 og DEMO-mærket i vindue og terminal.
- `web/web.blood`, `web/site/main.js`, `web/site/index.html`: web-knap, hjulmenu, gamepad og eksporterne `umoria_demo_*`.
