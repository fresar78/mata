# Mata

Mobilanpassad webbapp på svenska som ger middagsförslag. Används av Fredrik och hushållet i mobilen.

## Teknik
- Ren HTML/CSS/JS utan ramverk eller byggsteg: `index.html`, `style.css`, `app.js`.
- Publiceras på GitHub Pages från ett publikt repo (`mata`).
- Recepten ligger i `data/recipes.json` och läses med `fetch`.
- All text i appen är på svenska.
- Appikon och hemskärm: `manifest.json` (namn "Mata", temafärg #e2412b) och `icons/`. Motiv: tomatröd rundad kvadrat, vit tallrik med saffransgul (#f6b93b) mitt, vit gaffel och kniv, inga bokstäver. `icon.svg` är originalet (även favicon). `icon-180.png` (apple-touch-icon) och `icon-maskable-512.png` är helt fyllda utan rundning (iPhone/Android rundar och beskär själva). `icon-192.png`/`icon-512.png` har genomskinliga rundade hörn.

## Flöde (en fråga per skärm, stora knappar)
1. **Vad vill du äta?** Kött / Fisk / Vegetariskt / Spelar ingen roll
2. **Hur mycket tid har du?** Under 20 min / Under 40 min / Gott om tid
3. **Hur många portioner?** 2 / 4 / 6
4. **Förslag:** upp till 5 rätter som matchar, sorterade efter betyg (högst först). Varje kort visar titel, tid, betyg och källa. Knapp "Börja om".
5. **Rättkort** (när man trycker på ett förslag):
   - Titel, tid, betyg, portioner, källa.
   - Ingredienslista med kryssrutor: "Bocka av det du har hemma eller det du har lagt i korgen". Inget är ibockat från början. Ingen separat inköpslista.
   - Mängderna räknas om efter valt antal portioner (t.ex. 4 → 2 halverar) och avrundas till rimliga tal (1,5 dl, 15 g). Ingredienser utan mängd (t.ex. "salt") visas som de är.
   - Länk "Öppna receptet hos Köket/Arla ↗" till originalreceptets sida (öppnas i ny flik).
   - Knapp "← Tillbaka till förslagen".

Fråga INTE vad som finns hemma innan förslagen visas. Det sköts på rättkortet.

Om inga recept matchar: visa "Inga träffar, prova mer tid" och "Börja om".

## Receptdata (`data/recipes.json`)
En lista med objekt:
```json
{
  "id": "arla-kycklinggryta-med-curry",
  "title": "Kycklinggryta med curry",
  "source": "Arla",
  "url": "https://www.arla.se/recept/kycklinggryta-med-curry/",
  "image": "https://...",
  "category": "kott",
  "minutes": 30,
  "servings": 4,
  "rating": 4.1,
  "ratingCount": 40,
  "ingredients": [
    {"text": "500 g kycklinglårfilé", "prefix": "", "amount": 500, "amountTo": null, "unit": "g", "name": "kycklinglårfilé"},
    {"text": "2-3 msk curry", "prefix": "", "amount": 2, "amountTo": 3, "unit": "msk", "name": "curry"},
    {"text": "salt", "prefix": "", "amount": null, "amountTo": null, "unit": "", "name": "salt"}
  ]
}
```
- `category`: `kott`, `fisk` eller `veg`.
- `source`: `Köket` eller `Arla` (ICA spärrar robotar, se nedan).
- `ingredients`: `text` är originalet. `amount`/`amountTo` (vid intervall som "2-3"), `unit` och `name` används för att räkna om portioner. `amount` är `null` när mängd saknas. `prefix` är t.ex. "ca".
- `scripts/scan_cache.json` sparar ingredienserna som text. Uppdelningen görs när listan byggs (`python scripts/fetch_recipes.py --max 0` bygger om utan att läsa sajterna).

## Receptinsamling (senare steg)
- Ett skript (t.ex. `scripts/fetch_recipes.py`) hämtar recept i förväg från Köket.se och Arla (ICA spärrar robotar) och skriver `data/recipes.json`.
- Ta bara med högt betygsatta recept (t.ex. betyg ≥ 4,0 och tillräckligt många röster).
- Spara bara metadata och länk, inte hela tillagningstexten. Användaren läser tillagningen på originalsidan.
- Uppdateras automatiskt, t.ex. en gång i veckan via GitHub Actions.

### Så fungerar skriptet (byggt i steg 2)
- `python scripts/fetch_recipes.py --max 300` läser högst 300 sidor per sajt, med en sekunds paus mellan anropen, och följer sajternas robots.txt. Tester: `python -m unittest discover -s scripts`.
- **ICA är inte med:** ica.se svarar 403 (stänger ute automatiska besökare). Försök inte ta sig förbi det.
- `scripts/scan_cache.json` minns lästa sidor, så att varje körning fortsätter där förra slutade. Den ska ligga i Git.
- Kategorin bestäms av ingredienserna (inte titeln). Regler och gränser (betyg ≥ 4,0, minst 10 röster) står överst i skriptet.
- Veckokörning (steg 4): `.github/workflows/uppdatera-recept.yml`, måndagar 03:00 UTC, högst 1500 sidor och 60 minuter. **Bara Köket:** Arla stänger ute GitHubs servrar (Fredriks beslut 2026-11-29). Arla körs för hand från datorn: `python scripts/fetch_recipes.py --kallor arla`. Kan startas för hand under Actions på GitHub. Blir röd (mejl) om en sajt verkar stänga ute skriptet eller om listan krymper mer än 20 %.

## Arbetsordning
1. Grundappen med 15 påhittade testrecept (5 per kategori).
2. Receptinsamlingsskriptet.
3. Publicering på GitHub Pages.
4. Automatisk veckovis uppdatering.

## Stil
- Mobil först, stora tryckytor (minst 44 px), tydlig text.
- Enkel och vänlig, ska fungera i både ljust och mörkt läge.
