"""Hämtar middagsrecept från Köket.se och Arla och skriver data/recipes.json.

Sparar bara metadata och länk (titel, tid, portioner, betyg, ingredienser),
aldrig tillagningstexten. Användaren läser den på originalsidan.

Sajterna har tusentals sidor. Skriptet minns därför vilka sidor det redan läst
(scripts/scan_cache.json) och läser bara ett begränsat antal per körning.
Listan växer för varje körning.

ICA är inte med: ica.se stänger ute automatiska besökare (svarar 403).

Kör:  python scripts/fetch_recipes.py            (standard: 300 sidor per sajt)
      python scripts/fetch_recipes.py --max 1000
      python scripts/fetch_recipes.py --max 0     (läs inget nytt, bygg bara om listan)

Bara Pythons standardbibliotek används.
"""

from __future__ import annotations

import argparse
import html
import json
import random
import re
import sys
import threading
import time
import urllib.error
import urllib.request
import urllib.robotparser
from datetime import date, timedelta
from pathlib import Path

ROT = Path(__file__).resolve().parent.parent
CACHE_FIL = ROT / "scripts" / "scan_cache.json"
UT_FIL = ROT / "data" / "recipes.json"

USER_AGENT = "Mozilla/5.0 (compatible; receptbot/1.0)"
PAUS_SEKUNDER = 1.0  # högst ett anrop per sekund och sajt

# Vilka recept som kommer med i appen
MIN_BETYG = 4.0
MIN_ROSTER = 10

# Hur ofta redan lästa sidor läses om
OMLAS_MIDDAG_DAGAR = 30  # betyget kan ändras
OMLAS_OVRIGT_DAGAR = 365  # t.ex. kakor och artiklar

KALLOR = {
    "koket": {
        "namn": "Köket",
        "sitemaps": ["https://www.koket.se/sitemap.xml"],
        "robots": "https://www.koket.se/robots.txt",
    },
    "arla": {
        "namn": "Arla",
        "sitemaps": [
            "https://www.arla.se/sitemap.xml?type=Modules.Recipes.Business.SitemapUrlWriter.RecipeSitemapUrlWriter"
        ],
        "robots": "https://www.arla.se/robots.txt",
    },
}

# Ord i adressen som nästan alltid betyder att sidan inte är en middag.
# Sparar tusentals onödiga anrop.
SKIPPA_ORD = {
    "tarta", "tartor", "kaka", "kakor", "kladdkaka", "cheesecake", "bulle", "bullar",
    "muffins", "muffin", "cupcakes", "scones", "kex", "biskvier", "cookies", "brownies",
    "glogg", "drink", "drinkar", "cocktail", "cocktails", "smoothie", "smoothies", "lemonad",
    "saft", "sylt", "marmelad", "fudge", "godis", "praliner", "tryffel", "kola", "knack",
    "glass", "sorbet", "mousse", "dessert", "efterratt", "efterratter", "pudding",
    "tips", "guide", "viner", "dryckestips", "recensioner",
    "vafflor", "semlor", "semla", "lussekatter", "pepparkakor", "pepparkaka", "bakning",
    "efterratter_och_godis", "drycker", "baka",
}

VEG_MARKORER = (
    "vego", "vegetar", "vegan", "soja", "quorn", "oumph", "växtbaser", "planted",
    "anamma", "tofu", "seitan", "halloumi",
)
# Vanliga ord, eller reguljära uttryck när ordet finns inuti andra ord
# ("färs" i "färsk", "anka" i "planka", "gris" i "grissini").
KOTT_ORD = (
    "kött", r"färs(?!k)", "fläsk", "bacon", "skinka", "korv", "kyckling", "kalkon", r"\banka",
    "ankbröst", "anklår", r"lamm(?!sallad)", "nötkött", "nötfärs", "oxfilé", "oxkött", "entrecôte", "entrecote",
    r"(?<![a-zåäö])biff(?!tomat)", "salsiccia", "testikel", r"\brostas", "njure", "njurar",
    "oxtunga", "kalvtunga", "bräss", "märgben", "fläsklägg", "talg", "ister", "råkbröst", r"\bråka", "duva", "fasan", "rapphöna",
    "vaktel", "kanin", r"\bhare\b", "vildsvin", r"\bripa", "struts", "oxbringa", "oxsvans",
    "fågel", "merguez", r"kebab(?!krydd)", r"gyros(?!krydd)", "fläskfärs", "chorizo", "pancetta", "prosciutto", "salami", "kassler", "karré",
    "högrev", r"hjort(?!ron)", "älg", "renskav", "vilt", "lever", "kalv", "revben", "fläskfilé",
    "fläskkarré", "kotlett", "schnitzel", "sidfläsk", r"gris(?!sini)", "pulled pork", "chicken",
    "rostbiff", "lövbiff", "flankstek", "ryggbiff", "bresaola", "nduja", "serrano",
    "parmaskinka", "köttbullar", "falukorv", "prinskorv", "isterband", "kycklinglår",
)
FISK_ORD = (
    "lax", "torsk", "sej", "kolja", "fisk", "räk", "tonfisk", "sill", "makrill", "kräft",
    "hummer", "humr", "mussl", "kammussl", "havskräft", "langust", "skaldjur", "löjrom", "stenbitsrom", "forellrom", "pilgrimsmussl",
    "bläckfisk", "gös", "abborre", "röding", "hälleflundra", "rödspätta", "krabba",
    "tilapia", "pangasius", "sardin", "regnbåge", "forell", "gädda", "strömming",
    "piggvar", "havskatt", "kungsfisk", "scampi", "calamares", "ostron", "vitling",
)
# Små inslag som gör rätten icke-vegetarisk men inte till en kött- eller fiskrätt.
SMA_KOTT = ("kycklingbuljong", "hönsbuljong", "kalvfond", "oxbuljong", "köttbuljong",
            "kalvbuljong", "viltfond", "kycklingfond", "oxfond", "köttfond", "buljongtärning kött",
            "kycklingpulver", "köttbuljongpulver")
SMA_FISK = ("fisksås", "ansjovis", "fiskbuljong", "fiskfond", "skaldjursfond", "kaviar",
            "worcestershire", "ostronsås", "sardell")


# ---------- Tolkning ----------

def las_minuter(varde) -> int | None:
    """'PT1H30M' -> 90. Returnerar None om tiden saknas eller är 0."""
    if not isinstance(varde, str):
        return None
    m = re.fullmatch(r"P(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?)?", varde.strip())
    if not m:
        return None
    d, h, mi, _ = (int(x) if x else 0 for x in m.groups())
    total = d * 1440 + h * 60 + mi
    return total or None


def las_portioner(varde) -> int | None:
    if isinstance(varde, list):
        varde = varde[0] if varde else None
    if isinstance(varde, (int, float)):
        return int(varde) or None
    if isinstance(varde, str):
        m = re.search(r"\d+", varde)
        if m and int(m.group()) > 0:
            return int(m.group())
    return None


def som_lista(varde) -> list[str]:
    if varde is None:
        return []
    if isinstance(varde, str):
        return [d.strip() for d in varde.split(",") if d.strip()]
    if isinstance(varde, list):
        return [str(d).strip() for d in varde if str(d).strip()]
    return [str(varde)]


def las_bild(varde) -> str:
    if isinstance(varde, list):
        varde = varde[0] if varde else ""
    if isinstance(varde, dict):
        varde = varde.get("url", "")
    return varde if isinstance(varde, str) and varde.startswith("https://") else ""


def stada_ingredienser(rader: list, kalla: str) -> list[str]:
    ut = []
    for rad in rader:
        if not isinstance(rad, str):
            continue
        t = html.unescape(rad).strip()
        t = re.sub(r"\s*\b(från\s+)?Arla( Köket)?®\s*", " ", t)
        t = t.replace("®", "").replace("™", "")
        t = re.sub(r"\s+", " ", t).strip(" ,")
        if not t:
            continue
        # Köket blandar in rubriker som "Dragonsås" eller "Servering" bland ingredienserna.
        if kalla == "koket" and t[0].isupper() and not re.search(r"\d", t):
            continue
        ut.append(t)
    return list(dict.fromkeys(ut))  # utan dubbletter, t.ex. "salt" två gånger


BRAK = {"½": 0.5, "¼": 0.25, "¾": 0.75, "⅓": 1 / 3, "⅔": 2 / 3}
_NUM = r"(?:\d+\s+\d+/\d+|\d+/\d+|\d+(?:[.,]\d+)?[½¼¾⅓⅔]?|[½¼¾⅓⅔])"
ENHETER = (
    "kg", "hg", "g", "mg", "liter", "l", "dl", "cl", "ml", "msk", "tsk", "krm", "st", "portioner",
    "port", "förpackningar", "förpackning", "förp", "paket", "pkt", "burkar", "burk", "klyftor",
    "klyfta", "krukor", "kruka", "knippen", "knippe", "knippa", "skivor", "skiva", "cm", "bitar",
    "bit", "påsar", "påse", "flaskor", "flaska", "askar", "ask", "tärningar", "tärning", "nypa",
    "kvistar", "kvist", "blad", "stjälkar", "stjälk", "huvuden", "huvud",
)
_INGREDIENS = re.compile(
    rf"^(?P<prefix>(?:ca\.?|cirka|ungefär|ev\.?)\s+)?"
    rf"(?P<a>{_NUM})(?:\s*[-–]\s*(?P<b>{_NUM}))?(?=\s|[^\W\d_]|$)\s*"
    rf"(?:(?P<unit>{'|'.join(ENHETER)})\b\.?)?\s*(?P<name>.*)$",
    re.I,
)


def las_tal(text: str) -> float:
    """'1,5' -> 1.5, '2½' -> 2.5, '1 1/2' -> 1.5, '½' -> 0.5."""
    text = text.strip()
    if "/" in text:
        delar = text.split()
        hel = float(delar[0]) if len(delar) == 2 else 0.0
        t, n = delar[-1].split("/")
        return hel + int(t) / int(n)
    if text[-1] in BRAK:
        return (float(text[:-1].replace(",", ".")) if len(text) > 1 else 0.0) + BRAK[text[-1]]
    return float(text.replace(",", "."))


def las_ingrediens(text: str) -> dict:
    """'2½ dl vispgrädde' -> mängd 2.5, enhet 'dl', namn 'vispgrädde'.
    Ingredienser utan mängd (t.ex. 'salt') får amount None."""
    ut = {"text": text, "prefix": "", "amount": None, "amountTo": None, "unit": "", "name": text}
    m = _INGREDIENS.match(text)
    if not m:
        return ut
    try:
        a = las_tal(m["a"])
        b = las_tal(m["b"]) if m["b"] else None
    except (ValueError, ZeroDivisionError):
        return ut
    ut.update(
        prefix=(m["prefix"] or "").strip(),
        amount=round(a, 3),
        amountTo=round(b, 3) if b is not None else None,
        unit=(m["unit"] or "").lower(),
        name=m["name"].strip(),
    )
    return ut


MIDDAGSORD = ("huvudrätt", "middag", "varmrätt", "matlåda", "kvällsmat")
INTE_MIDDAG = ("efterrätt", "dessert", "fika", "bakning", "godis", "dryck")


def ar_middag(kategorier: list[str]) -> bool:
    k = " ".join(kategorier).lower()
    return any(o in k for o in MIDDAGSORD) and not any(o in k for o in INTE_MIDDAG)


def bestam_kategori(ingredienser: list[str]) -> str | None:
    """Returnerar 'kott', 'fisk', 'veg' eller None om det är oklart.

    Bara ingredienserna används. Titeln lurar lätt ("Morotsbiffar", "Fiskpinnar av tofu").
    """
    rader = [i.lower() for i in ingredienser]
    # Rader med vegetariska ersättningar (t.ex. "vegofärs") räknas inte som kött.
    rader = [r for r in rader if not any(v in r for v in VEG_MARKORER)]

    def innehaller(ordlista, undantag=()):
        for r in rader:
            r2 = r
            for u in undantag:
                r2 = r2.replace(u, "")
            if any(re.search(o, r2) for o in ordlista):
                return True
        return False

    sma = SMA_KOTT + SMA_FISK
    kott = innehaller(KOTT_ORD, sma)
    fisk = innehaller(FISK_ORD, sma)
    if kott:
        return "kott"
    if fisk:
        return "fisk"
    if innehaller(sma):
        return None  # t.ex. grönsaksrätt med kycklingbuljong eller fisksås
    return "veg"


def hitta_recept_jsonld(sida: str) -> dict | None:
    block = re.findall(
        r'<script[^>]*type="application/ld(?:\+|&#x2B;)json"[^>]*>(.*?)</script>', sida, re.S | re.I
    )
    for b in block:
        try:
            data = json.loads(b.strip())
        except json.JSONDecodeError:
            continue
        kandidater = data if isinstance(data, list) else data.get("@graph", [data])
        for k in kandidater:
            if isinstance(k, dict) and "Recipe" in str(k.get("@type", "")) + str(k.get("type", "")):
                return k
    return None


def tolka_recept(sida: str, url: str, kalla: str) -> dict | None:
    """Gör om en receptsida till appens format. None om det inte är en middag."""
    r = hitta_recept_jsonld(sida)
    if not r or not ar_middag(som_lista(r.get("recipeCategory")) + som_lista(r.get("keywords"))):
        return None
    titel = html.unescape(str(r.get("name", ""))).strip()
    minuter = las_minuter(r.get("totalTime"))
    ingredienser = stada_ingredienser(r.get("recipeIngredient") or [], kalla)
    if not titel or not minuter or not ingredienser:
        return None
    betyg = r.get("aggregateRating") or {}
    try:
        rating = round(float(betyg.get("ratingValue")), 1)
        antal = int(float(betyg.get("ratingCount") or betyg.get("reviewCount") or 0))
    except (TypeError, ValueError):
        rating, antal = 0.0, 0
    slug = url.rstrip("/").rsplit("/", 1)[-1]
    return {
        "id": f"{kalla}-{slug}",
        "title": titel,
        "source": KALLOR[kalla]["namn"],
        "url": url,
        "image": las_bild(r.get("image")),
        "category": bestam_kategori(ingredienser),
        "minutes": minuter,
        "servings": las_portioner(r.get("recipeYield")) or 4,
        "rating": rating,
        "ratingCount": antal,
        "ingredients": ingredienser,
    }


def hitta_tips(sida: str, bas: str) -> list[str]:
    """Köket listar populära recept med betyg på varje sida. Returnerar adresserna
    till dem som har tillräckligt högt betyg, så att de kan läsas först."""
    monster = (r'\\?"url\\?":\\?"(/[^"\\]+)\\?",\\?"cookingTime\\?":\\?"[^"\\]*\\?",'
               r'\\?"ratingCount\\?":(\d+),\\?"ratingValue\\?":([\d.]+)')
    ut = []
    for sokvag, antal, betyg in re.findall(monster, sida):
        if float(betyg) >= MIN_BETYG and int(antal) >= MIN_ROSTER:
            ut.append(bas + sokvag)
    return ut


def skippa_adress(url: str) -> bool:
    delar = re.split(r"[/\-_]+", url.lower().split("://", 1)[-1].split("/", 1)[-1])
    return any(d in SKIPPA_ORD for d in delar) or url.lower().split("/", 3)[-1] in ("", "recept/")


# ---------- Nätverk ----------

def hamta(url: str) -> tuple[str, str]:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept-Language": "sv"})
    with urllib.request.urlopen(req, timeout=30) as svar:
        return svar.read().decode("utf-8-sig", "replace"), svar.geturl()


def las_sitemap(url: str) -> list[str]:
    text, _ = hamta(url)
    adresser = [html.unescape(a) for a in re.findall(r"<loc>\s*(.*?)\s*</loc>", text)]
    # En sitemap kan peka på fler sitemaps.
    if "<sitemapindex" in text:
        ut = []
        for a in adresser:
            time.sleep(PAUS_SEKUNDER)
            ut += las_sitemap(a)
        return ut
    return adresser


# ---------- Huvudflöde ----------

def ska_lasas(post: dict | None, idag: date) -> bool:
    if post is None:
        return True
    last = date.fromisoformat(post["checked"])
    dagar = OMLAS_MIDDAG_DAGAR if post.get("recipe") else OMLAS_OVRIGT_DAGAR
    return idag - last >= timedelta(days=dagar)


def skanna_kalla(kalla: str, cache: dict, max_sidor: int, las: threading.Lock, logg,
                 resultat: dict, slut: float | None = None) -> None:
    """Läser sidor från en sajt. Skriver statistik i resultat[kalla]:
    ok = lästa sidor, fel = misslyckade anrop, mojliga = sidor att välja bland."""
    info = KALLOR[kalla]
    stat = resultat[kalla] = {"ok": 0, "fel": 0, "mojliga": 0}
    robots = urllib.robotparser.RobotFileParser(info["robots"])
    try:
        robots.read()
    except Exception as fel:  # noqa: BLE001
        logg(f"{info['namn']}: kunde inte läsa robots.txt ({fel}), hoppar över")
        return
    # Vänta längre om sajten ber om det (Crawl-delay i robots.txt).
    paus = max(PAUS_SEKUNDER, float(robots.crawl_delay(USER_AGENT) or 0))

    adresser = []
    for s in info["sitemaps"]:
        try:
            adresser += las_sitemap(s)
        except Exception as fel:  # noqa: BLE001
            logg(f"{info['namn']}: kunde inte läsa sitemap {s} ({fel})")
    if robots.disallow_all:
        logg(f"{info['namn']}: robots.txt nekar oss (sajten svarade 401/403), hoppar över")
    if not adresser:
        logg(f"{info['namn']}: sitemap gav inga adresser (kan vara en spärrsida)")
    adresser = [a for a in dict.fromkeys(adresser) if not skippa_adress(a) and robots.can_fetch(USER_AGENT, a)]
    idag = date.today()

    with las:
        nya = [a for a in adresser if a not in cache]
        gamla = sorted(
            (a for a in adresser if a in cache and ska_lasas(cache[a], idag)),
            key=lambda a: cache[a]["checked"],
        )
    random.shuffle(nya)  # ett blandat urval ger alla kategorier från start
    ko = nya + gamla
    giltiga = set(adresser)
    stat["mojliga"] = len(adresser)
    logg(f"{info['namn']}: {len(adresser)} möjliga sidor, {len(nya)} olästa, läser högst {max_sidor} nu")

    traffar = 0
    i = 0
    while ko and i < max_sidor:
        if slut is not None and time.monotonic() > slut:
            logg(f"{info['namn']}: tidsgränsen nådd, sparar det som hunnits")
            break
        url = ko.pop(0)
        i += 1
        sida = ""
        borta = False
        time.sleep(paus)
        try:
            sida, slutadress = hamta(url)
            recept = tolka_recept(sida, slutadress, kalla)
        except urllib.error.HTTPError as fel:
            if fel.code in (404, 410):
                recept, borta = None, True
            elif fel.code == 429 or fel.code >= 500:
                stat["fel"] += 1
                logg(f"{info['namn']}: sajten svarar {fel.code}, slutar för den här gången")
                break
            else:
                stat["fel"] += 1
                logg(f"{info['namn']}: {fel.code} för {url}")
                continue
        except Exception as fel:  # noqa: BLE001
            stat["fel"] += 1
            logg(f"{info['namn']}: fel för {url} ({fel})")
            continue
        stat["ok"] += 1
        with las:
            gammalt = (cache.get(url) or {}).get("recipe")
            if recept is None and gammalt and not borta:
                # Ett recept som fanns förut tas bara bort om sidan verkligen är borta (404/410).
                # En tillfälligt konstig sida (t.ex. robotkontroll) ska inte sudda ut det.
                recept = gammalt
            cache[url] = {"checked": idag.isoformat(), "recipe": recept}
            # Tips om populära recept läses före resten av kön.
            if kalla == "koket":
                bas = "https://www.koket.se"
                tips = [t for t in dict.fromkeys(hitta_tips(sida, bas))
                        if t in giltiga and t not in cache and t in ko]
                for t in tips:
                    ko.remove(t)
                ko[:0] = tips
        traffar += recept is not None
        if i % 50 == 0:
            logg(f"{info['namn']}: {i}/{max_sidor} lästa, {traffar} middagsrecept")
    logg(f"{info['namn']}: klar, {traffar} middagsrecept bland {i} lästa sidor")


def bygg_lista(cache: dict) -> list[dict]:
    ut = []
    sedda = set()
    for post in cache.values():
        r = post.get("recipe")
        if not r:
            continue
        # Räkna om kategorin, så att förbättrade regler gäller även redan lästa recept.
        ingredienser = list(dict.fromkeys(r.get("ingredients", [])))  # utan dubbletter
        r = dict(r, ingredients=ingredienser, category=bestam_kategori(ingredienser))
        # Minnesfilen har ingredienserna som text. I appens lista delas de upp i
        # mängd, enhet och namn, så att appen kan räkna om efter antal portioner.
        r["ingredients"] = [las_ingrediens(t) for t in ingredienser]
        if not r["category"]:
            continue
        if r["rating"] < MIN_BETYG or r["ratingCount"] < MIN_ROSTER:
            continue
        if r["id"] in sedda:
            continue
        sedda.add(r["id"])
        ut.append(r)
    ut.sort(key=lambda r: (-r["rating"], -r["ratingCount"], r["title"]))
    return ut


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(description="Hämtar middagsrecept till Mata.")
    p.add_argument("--max", type=int, default=300, help="högst så många sidor per sajt (standard 300)")
    p.add_argument("--kallor", default="koket,arla", help="vilka sajter, t.ex. 'arla'")
    p.add_argument("--minuter", type=float, default=None, help="sluta läsa nya sidor efter så många minuter")
    args = p.parse_args()
    slut = time.monotonic() + args.minuter * 60 if args.minuter else None
    resultat: dict = {}

    cache = json.loads(CACHE_FIL.read_text(encoding="utf-8")) if CACHE_FIL.exists() else {}
    las = threading.Lock()
    logg_las = threading.Lock()

    def logg(text):
        with logg_las:
            print(text, flush=True)

    def spara():
        # En rad per sida, så att ändringarna i Git blir små och lätta att läsa.
        with las:
            rader = [
                json.dumps(k, ensure_ascii=False) + ":" + json.dumps(cache[k], ensure_ascii=False, separators=(",", ":"))
                for k in sorted(cache)
            ]
        CACHE_FIL.write_text("{\n" + ",\n".join(rader) + "\n}\n", encoding="utf-8")

    if args.max > 0:
        tradar = [
            threading.Thread(target=skanna_kalla, args=(k, cache, args.max, las, logg, resultat, slut))
            for k in args.kallor.split(",") if k in KALLOR
        ]
        for t in tradar:
            t.start()
        try:
            for t in tradar:
                t.join()
        finally:
            spara()
    else:
        spara()

    recept = bygg_lista(cache)
    if not recept:
        print("Inga recept klarade kraven. data/recipes.json lämnas orörd.")
        return 1
    try:
        tidigare = len(json.loads(UT_FIL.read_text(encoding="utf-8")))
    except (OSError, ValueError):
        tidigare = 0
    if tidigare and len(recept) < tidigare * 0.8:
        print(f"Listan skulle krympa från {tidigare} till {len(recept)} recept (mer än 20 %). "
              "Något verkar fel, så data/recipes.json lämnas orörd.")
        return 3
    UT_FIL.write_text(json.dumps(recept, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    per_kat = {k: sum(r["category"] == k for r in recept) for k in ("kott", "fisk", "veg")}
    print(f"Skrev {len(recept)} recept till data/recipes.json {per_kat}")

    problem = [k for k, s in resultat.items() if blockerad(s)]
    if problem:
        print("VARNING: insamlingen verkar stoppad hos: " + ", ".join(KALLOR[k]["namn"] for k in problem)
              + ". Sajten kan ha stängt ute skriptet. Det som hunnits är sparat.")
        return 2
    return 0


def blockerad(stat: dict) -> bool:
    """Sant om en sajt inte gick att läsa: inga sidor att välja bland,
    eller fler misslyckade anrop än lyckade."""
    if stat["mojliga"] == 0:
        return True
    return stat["fel"] > 0 and stat["fel"] >= stat["ok"]


if __name__ == "__main__":
    sys.exit(main())
