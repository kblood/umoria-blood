# Mål: real time med klik-styring og animationer

Fastlagt af brugeren 2027-01-01. Real time skal styres som i et action-rollespil (Diablo som
reference for styringen): man går og angriber med klik, og spiller og monstre har
angrebsanimationer og vender den vej, de går. Grafik, navne og udtryk er vores egne.

## Status

- **Trin 1 er bygget** i 2D og på brættet, på mus og touch: klik på et fjernt felt går derhen, klik
  på et synligt monster går hen til det og angriber (i real time på ventetiden, i turn-tilstand et
  trin eller ét angreb pr. klik), og holdt knap følger markøren. Detaljer og hvad der ikke er
  prøvet: [touch-ui.md](touch-ui.md).
- **Trin 2–7 er ikke startet.** Ingen animationer og ingen ny grafik.

## Trin

1. **Klik for at gå og angribe.** Klik på et fjernt felt går derhen. Klik på et monster går hen til
   det og angriber med ventetid, indtil det dør, man klikker noget andet, eller man er i fare.
   Holdt museknap følger markøren.
2. **Hændelser fra `core`** (flyt, angreb, ramt, død), som visningerne læser.
3. **Bevægelse mellem felter.** Figurer glider fra felt til felt. Reglerne bliver på gitteret.
4. **Retninger.** Hver figur husker, hvilken vej den vender (8 retninger i reglerne).
5. **Animationer uden ny grafik, for alle figurer:** spejlvending, gå-hop, udfald ved angreb,
   blink når man bliver ramt, fald ved død.
6. **Rigtige animationsbilleder:** først helten og 3-4 monstre som prøve, derefter én
   kropstype ad gangen (familier som slanger, flagermus, humanoider deler bevægelser).
7. Brætspils-visningen først, derefter 2D og 3D.

## Omfang af grafikken

279 væsener × 8 retninger × flere billeder for gang og angreb er titusindvis af billeder. Det er
for meget til billedgenerering i ensartet kvalitet. Derfor kropstyper, færre retninger
(spejlede) og trin 5 som grundlag for alle.

Se også [plan-controls-realtime.md](plan-controls-realtime.md) og [graphics.md](graphics.md).
