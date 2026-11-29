"""Tester för fetch_recipes.py. Kör: python -m unittest discover -s scripts"""

import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fetch_recipes as f  # noqa: E402


def sida(recept: dict, typ='application/ld+json') -> str:
    return f'<html><script type="{typ}">{json.dumps(recept, ensure_ascii=False)}</script></html>'


EXEMPEL = {
    "@type": "Recipe",
    "name": "Kycklinggryta med curry ",
    "totalTime": "PT30M",
    "recipeYield": "4 port",
    "recipeCategory": "Huvudrätt, Middag",
    "image": "https://images.arla.com/bild.jpg",
    "recipeIngredient": ["500 g kycklinglårfilé", "1 msk Arla Köket® Smör- & rapsolja", "salt"],
    "recipeInstructions": [{"@type": "HowToStep", "text": "Hemlig tillagningstext"}],
    "aggregateRating": {"ratingValue": "4.1", "ratingCount": "40"},
}


class Tolkning(unittest.TestCase):
    def test_minuter(self):
        self.assertEqual(f.las_minuter("PT30M"), 30)
        self.assertEqual(f.las_minuter("PT1H30M"), 90)
        self.assertEqual(f.las_minuter("PT2H"), 120)
        self.assertIsNone(f.las_minuter("PT00M"))
        self.assertIsNone(f.las_minuter(""))
        self.assertIsNone(f.las_minuter(None))

    def test_portioner(self):
        self.assertEqual(f.las_portioner("4 portioner"), 4)
        self.assertEqual(f.las_portioner(["6 port"]), 6)
        self.assertIsNone(f.las_portioner("några"))

    def test_arla_sida(self):
        r = f.tolka_recept(sida(EXEMPEL, "application/ld&#x2B;json"), "https://www.arla.se/recept/kycklinggryta-med-curry/", "arla")
        self.assertEqual(r["id"], "arla-kycklinggryta-med-curry")
        self.assertEqual(r["title"], "Kycklinggryta med curry")
        self.assertEqual((r["minutes"], r["servings"], r["rating"], r["ratingCount"]), (30, 4, 4.1, 40))
        self.assertEqual(r["category"], "kott")
        self.assertEqual(r["source"], "Arla")
        self.assertIn("1 msk Smör- & rapsolja", r["ingredients"])
        self.assertEqual(f.stada_ingredienser(["125 g Svenskt Smör från Arla®"], "arla"), ["125 g Svenskt Smör"])
        self.assertNotIn("Hemlig tillagningstext", json.dumps(r, ensure_ascii=False))

    def test_inte_middag(self):
        tarta = dict(EXEMPEL, recipeCategory="Efterrätt, Fika")
        self.assertIsNone(f.tolka_recept(sida(tarta), "https://www.arla.se/recept/x/", "arla"))
        self.assertIsNone(f.tolka_recept("<html>ingen data</html>", "https://www.koket.se/x", "koket"))

    def test_koket_rubriker_tas_bort(self):
        rader = ["4 port ris", "salt", "Dragonsås", "2 dl majonnäs", "Servering", "1 kruka färsk dragon"]
        self.assertEqual(f.stada_ingredienser(rader, "koket"), ["4 port ris", "salt", "2 dl majonnäs", "1 kruka färsk dragon"])

    def test_saknat_betyg(self):
        utan = {k: v for k, v in EXEMPEL.items() if k != "aggregateRating"}
        r = f.tolka_recept(sida(utan), "https://www.koket.se/x", "koket")
        self.assertEqual((r["rating"], r["ratingCount"]), (0.0, 0))


class Mangd(unittest.TestCase):
    def d(self, text):
        i = f.las_ingrediens(text)
        return (i["prefix"], i["amount"], i["amountTo"], i["unit"], i["name"])

    def test_vanliga(self):
        self.assertEqual(self.d("500 g kycklingfilé"), ("", 500, None, "g", "kycklingfilé"))
        self.assertEqual(self.d("2½ dl vispgrädde"), ("", 2.5, None, "dl", "vispgrädde"))
        self.assertEqual(self.d("½ tsk salt"), ("", 0.5, None, "tsk", "salt"))
        self.assertEqual(self.d("1,25 dl porter"), ("", 1.25, None, "dl", "porter"))
        self.assertEqual(self.d("1 1/2 dl mjölk"), ("", 1.5, None, "dl", "mjölk"))
        self.assertEqual(self.d("2-3 msk dijonsenap"), ("", 2, 3, "msk", "dijonsenap"))
        self.assertEqual(self.d("1-1,2 kg piggvar"), ("", 1, 1.2, "kg", "piggvar"))
        self.assertEqual(self.d("ca 200 g halloumi"), ("ca", 200, None, "g", "halloumi"))
        self.assertEqual(self.d("500g nötfärs"), ("", 500, None, "g", "nötfärs"))
        self.assertEqual(self.d("4 port ris"), ("", 4, None, "port", "ris"))
        self.assertEqual(self.d("2 vitlöksklyftor"), ("", 2, None, "", "vitlöksklyftor"))
        self.assertEqual(self.d("1 l vatten"), ("", 1, None, "l", "vatten"))

    def test_enhet_inte_borjan_av_ord(self):
        self.assertEqual(self.d("2 gula lökar"), ("", 2, None, "", "gula lökar"))
        self.assertEqual(self.d("1 lime"), ("", 1, None, "", "lime"))
        self.assertEqual(self.d("2 stora tomater"), ("", 2, None, "", "stora tomater"))
        self.assertEqual(self.d("2 stjälkar blekselleri"), ("", 2, None, "stjälkar", "blekselleri"))

    def test_utan_mangd(self):
        for t in ("salt", "svartpeppar, nymalen", "smör, att steka i", "2+ 2 msk smör"):
            self.assertIsNone(f.las_ingrediens(t)["amount"], t)
            self.assertEqual(f.las_ingrediens(t)["name"], t)


class Kategori(unittest.TestCase):
    def k(self, titel, *ingredienser):
        return f.bestam_kategori(list(ingredienser))

    def test_titeln_lurar_inte(self):
        self.assertEqual(self.k("Morotsbiffar", "500 g morot", "2 ägg"), "veg")
        self.assertEqual(self.k("Råkbröst i ostsås", "8 råkbröst", "grädde"), "kott")
        self.assertEqual(self.k("Bönsallad", "250 g frysta sojabönor", "300 g kryddig korv, t ex merguez"), "kott")

    def test_kott_fisk_veg(self):
        self.assertEqual(self.k("Pasta", "400 g nötfärs", "1 burk krossade tomater"), "kott")
        self.assertEqual(self.k("Laxpasta", "400 g laxfilé", "pasta"), "fisk")
        self.assertEqual(self.k("Linsgryta", "2 dl röda linser", "1 burk kokosmjölk"), "veg")

    def test_lurendrejare(self):
        self.assertEqual(self.k("Spenatpasta", "100 g färsk spenat", "pasta"), "veg")
        self.assertEqual(self.k("Grillad tofu på planka", "1 paket tofu", "grissini"), "veg")
        self.assertEqual(self.k("Tacos", "500 g vegofärs", "tortilla"), "veg")
        self.assertEqual(self.k("Halloumiburgare", "halloumi", "hamburgerbröd"), "veg")

    def test_kott_vinner_over_fisk(self):
        self.assertEqual(self.k("Surf and turf", "oxfilé", "räkor"), "kott")

    def test_buljong_gor_oklart(self):
        self.assertIsNone(self.k("Svampsoppa", "champinjoner", "1 kycklingbuljongtärning"))
        self.assertIsNone(self.k("Thaigryta", "tofu", "2 msk fisksås"))
        self.assertEqual(self.k("Kycklinggryta", "kycklingfilé", "kycklingbuljong"), "kott")


class Urval(unittest.TestCase):
    def test_skippa_adress(self):
        self.assertTrue(f.skippa_adress("https://www.koket.se/rice-krispies-tarta"))
        self.assertTrue(f.skippa_adress("https://www.koket.se/lyxiga-tilltugg-till-glogg"))
        self.assertTrue(f.skippa_adress("https://www.koket.se/a/efterratter_och_godis/b"))
        self.assertFalse(f.skippa_adress("https://www.koket.se/kyckling-i-rott-vin"))
        self.assertFalse(f.skippa_adress("https://www.arla.se/recept/laxpasta/"))

    def test_matlada_ar_middag(self):
        self.assertTrue(f.ar_middag(["Matlåda"]))
        self.assertFalse(f.ar_middag(["Efterrätt", "Fika"]))
        self.assertFalse(f.ar_middag(["Efterrätt", "Middag"]))

    def test_fynd_fran_riktiga_recept(self):
        k = f.bestam_kategori
        self.assertEqual(k(["1 bifftomat", "1 burrata"]), "veg")
        self.assertEqual(k(["4 biffar (av bra kvalitet)", "2 dl majonnäs"]), "kott")
        self.assertEqual(k(["2 morötter", "zucchinibiffar"]), "veg")
        self.assertIsNone(k(["broccoli", "3 msk ostronsås"]))
        self.assertIsNone(k(["romansallad", "3 sardellfiléer"]))
        self.assertIsNone(k(["jasminris", "1 tsk kycklingfond, eller kycklingpulver"]))
        self.assertEqual(k(["800 g rostas", "potatis"]), "kott")
        self.assertEqual(k(["250 g tjurtestikel"]), "kott")
        self.assertEqual(k(["500 g vannameiräkor", "5 dl kycklingbuljong"]), "fisk")
        self.assertEqual(k(["halloumi", "1 dl hjortronsylt", "lammsallad", "1 tsk kebabkrydda"]), "veg")
        self.assertEqual(k(["600 g hjortfilé"]), "kott")

    def test_humrar(self):
        self.assertEqual(f.bestam_kategori(["2 kokta humrar", "100 g smör"]), "fisk")

    def test_tips(self):
        sida = (r'{\"url\":\"/provencalsk-kycklinggryta\",\"cookingTime\":\"40 min\",\"ratingCount\":853,\"ratingValue\":4.5,'
                r'{\"url\":\"/smaskiga-baconpannkakor\",\"cookingTime\":\"30 min\",\"ratingCount\":568,\"ratingValue\":3,')
        self.assertEqual(f.hitta_tips(sida, "https://www.koket.se"), ["https://www.koket.se/provencalsk-kycklinggryta"])

    def test_blockerad(self):
        self.assertTrue(f.blockerad({"ok": 0, "fel": 0, "mojliga": 0}))  # t.ex. robots.txt svarar 403
        self.assertTrue(f.blockerad({"ok": 0, "fel": 1, "mojliga": 500}))  # 429 direkt
        self.assertTrue(f.blockerad({"ok": 10, "fel": 40, "mojliga": 500}))
        self.assertFalse(f.blockerad({"ok": 0, "fel": 0, "mojliga": 500}))  # allt redan läst
        self.assertFalse(f.blockerad({"ok": 1495, "fel": 5, "mojliga": 500}))

    def test_bygg_lista(self):
        def post(id_, rating, antal, kat="veg"):
            ingr = ["2 dl linser"] if kat == "veg" else ["1 tsk fisksås"]
            return {"checked": "2026-11-29", "recipe": {"id": id_, "title": id_, "rating": rating, "ratingCount": antal, "ingredients": ingr}}
        cache = {
            "a": post("a", 4.5, 50), "b": post("b", 4.8, 20), "c": post("c", 3.9, 999),
            "d": post("d", 4.9, 3), "e": post("e", 4.7, 99, None), "f": {"checked": "2026-11-29", "recipe": None},
        }
        lista = f.bygg_lista(cache)
        self.assertEqual([r["id"] for r in lista], ["b", "a"])
        self.assertEqual(lista[0]["ingredients"][0]["amount"], 2)
        self.assertEqual(lista[0]["ingredients"][0]["unit"], "dl")


if __name__ == "__main__":
    unittest.main()
