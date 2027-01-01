# Auto-tilstand

Auto-tilstanden lader botten spille **din egen figur**, hvor den er lige nu. Den starter et nyt spil
til side. Du slår den til med `F6` eller knappen **Auto** og slår den fra med `F6` igen eller knappen
**Stop auto**. Når den slås fra, er figuren præcis der, hvor den stod, og du har styringen. Alt
andet end `F6` afbryder også botten og udføres samtidig.

Auto-tilstanden virker i tur-baseret spil og i realtid. I realtid handler botten kun, når uret lader
figuren handle (se [realtime.md](realtime.md)).

## Sådan bruges den

| Hvor | Start | Stop |
|---|---|---|
| Vindue (ASCII, 2D, 3D, brættet) | `F6` | `F6`, eller en anden tast (tasten udføres også) |
| Web | `F6`, knappen **Auto** i menulinjen, eller "Auto mode" i hjulmenuen | `F6`, knappen **Stop auto**, et klik, en tap eller en anden tast (handlingen udføres) |
| Terminal (`--mode tui`) | `F6` | `F6`, eller en anden tast |

Når auto-tilstanden kører, vises **AUTO** i hjørnet af billedet (og **REAL TIME**, hvis realtid er
slået til). Etiketten vises i alle visninger.

## Botten stopper selv, og siger hvorfor

Døden er permanent, så botten slår sig selv fra, før den kan få figuren dræbt. Grunden står i
beskeden (for eksempel `Auto mode off: HP is below 40%, a monster is in view, and there is no potion
or way back.`) og i `Autoplay.stop_reason`:

- **HP under 40 %, et monster i synsfeltet, ingen helbredsdrik, og ingen vej tilbage** (intet felt
  at træde til, der er længere væk fra monstrene). Lav HP alene er ikke fare: når intet er i
  synsfeltet, hviler botten, og når et monster er i synsfeltet, drikker den eller træder væk.
- **Sulten, og ingen mad i rygsækken**: fødeniveauet er under "svag", og der er ingen mad.
- **Fast**: der er gået 400 handlinger i træk uden nyt felt på kortet og uden nyt niveau.
- **Et menu åbner sig** (fx en butik, når botten går ind ad døren). Botten går ikke videre i menuer.
- **Figuren er død.**

Gemning virker som normalt: `Ctrl+S` gemmer figurens spil, også mens botten spiller.

## Hvad botten gør

Botten vælger én handling pr. tur (eller pr. tick i realtid) ud fra det, en spiller kan se eller
huske. Den bruger de samme `step`-kald som spilleren. Prioriteterne er i denne rækkefølge:

1. **Drik helbredsdrik** under 40 % HP.
1b. **Træk dig tilbage** under 40 % HP, når et monster er i synsfeltet men ikke ved siden af: et felt,
   der er længere væk fra alle synlige monstre end figuren står nu. Monsteret må så komme til.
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

## Garantier

- **Ingen separat figur.** Auto-tilstanden spiller den figur, der er på skærmen. Der er ingen kopi og ingen gendannelse.
- **Ingen tur uden spiltid.** En handling, der ikke tager tid, gentages ikke i det uendelige: efter 6 sådanne i træk tager botten en tur (en søgning).
- **Realtid.** Botten venter, til nedkølingen er forbi, og den flytter aldrig uret selv.
- **Klik og tryk** (touch/mus) styrer ikke botten: en klik-gang eller et klik-angreb er en handling
  for sig, og den afbryder botten (se [touch-ui.md](touch-ui.md)).
- **Menuer stopper botten.** Den handler aldrig, mens en menu er åben.

## Test

Testene ligger i `core/autoplay_tests.blood` og `app/app_tests.blood`:

- auto-tilstand spiller figuren, hvor den står, og beholder dens navn
- at slå den fra giver figuren tilbage, hvor den står, med grunden
- auto-tilstand er slukket som standard og gør intet, når den er slukket
- den kan ikke startes to gange, ikke i en menu og ikke for en død figur
- den hviler under 40 % HP, når intet er i synsfeltet, og træder væk fra et monster, der ikke står ved siden af
- den stopper selv under 40 % HP kun, når et monster er i synsfeltet, der ikke er drik, og der ikke er vej tilbage
- den stopper selv, når figuren er sulten uden mad, når en menu åbner sig, og når den er fast
- den forlader byen og går ned
- i realtid handler botten én gang pr. tick, og en handling flytter aldrig uret selv
- den handler på hver tick og passerer aldrig en tick uden spiltid
- F6 slår den til og fra uden at udføre handlingen, og en anden tast tager styringen og udføres
- F8 giver realtid, og etiketten viser AUTO og REAL TIME
- rapport over 8 frø (3000 handlinger pr. frø, højst)

## Rapport

**Forældet:** tallene nedenfor er fra før reglen om 40 % HP blev ændret (2027-01-01). Botten stoppede
dengang ved 40 % HP uanset om der var fare. Rapporten er ikke kørt igen.

Kørt med `blood test -k "auto report" --show-output`, 8 frø, højst 3000 handlinger pr. frø:

| Frø | Handlinger | Maks. dybde | Clvl | Stop-grund |
|---|---|---|---|---|
| 1 | 264 | 1 | 1 | HP under 40 % |
| 2 | 3000 | 6 | 6 | (kørte til loftet) |
| 3 | 827 | 2 | 2 | HP under 40 % |
| 4 | 495 | 3 | 3 | HP under 40 % |
| 5 | 1192 | 2 | 3 | fast |
| 6 | 952 | 2 | 3 | HP under 40 % |
| 7 | 1879 | 5 | 6 | HP under 40 % |
| 8 | 2157 | 4 | 4 | HP under 40 % |

- **Gennemsnitlig maksimal dybde: 3,1**, dybeste 6.
- **Handlinger uden spiltid: 0.**
- Botten stoppede selv i 6 af 8 frø, og i 1 fordi den var fast. Det er forventet, men det betyder også, at den
  næsten aldrig når dybt, før den stopper. Den hviler ikke, før HP er under 40 %, for da stopper den.

## Svagheder

- **Botten hviler først, når intet er i synsfeltet.** Det er den nye regel; den forældede rapport ovenfor
  viser den gamle, hvor botten stoppede under 40 % HP. Ny rapport mangler.
- **Ingen indkøb.** Botten køber ikke mad eller drikke, så den kan sulte.
- **Rubel graves ikke igennem.** Gange, der er blokeret af rubel, er uden for botens rute.
- **Usynlige monstre** finder botten kun ved at blive ramt og slå rundt.
- **Ingen afstandsangreb og ingen magi.** Botten bruger kun nærkamp og drikke.
- **Døre, der sidder fast**, bankes op i stedet for at åbnes.
- **Gamepad og berøring er ikke testet med auto-tilstand** ud over mus og tap i headless Chromium.
- Rapporten er kørt én gang. Den er ikke en statistisk undersøgelse.

## Kode

- `core/autoplay.blood`: botten, faremålet og start/stop.
- `core/autoplay_tests.blood`: kerne-testene.
- `app/main.blood`, `app/keys.blood`: F6, F8, etiketten og uret i vindue og terminal.
- `web/web.blood`, `web/site/main.js`, `web/site/index.html`: knapperne, uret og eksporterne `umoria_auto_*` og `umoria_realtime_*`.
