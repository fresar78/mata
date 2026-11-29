// Mata – middagsförslag. Ren JavaScript utan ramverk.
"use strict";

const app = document.getElementById("app");

const KATEGORIER = [
  { varde: "kott", text: "🥩 Kött" },
  { varde: "fisk", text: "🐟 Fisk" },
  { varde: "veg", text: "🥦 Vegetariskt" },
  { varde: "alla", text: "🤷 Spelar ingen roll" },
];

const TIDER = [
  { varde: 20, text: "⚡ Under 20 min" },
  { varde: 40, text: "⏱️ Under 40 min" },
  { varde: Infinity, text: "🕰️ Gott om tid" },
];

const PORTIONER = [2, 4, 6];
const MAX_FORSLAG = 5;

let recept = [];
const val = { kategori: null, tid: null, portioner: null };
let senasteForslag = [];

// ---------- Hjälpfunktioner ----------

function el(tagg, attribut = {}, ...barn) {
  const nod = document.createElement(tagg);
  for (const [nyckel, varde] of Object.entries(attribut)) {
    if (nyckel === "onclick") nod.addEventListener("click", varde);
    else if (nyckel === "onchange") nod.addEventListener("change", varde);
    else if (nyckel === "class") nod.className = varde;
    else if (varde === true) nod.setAttribute(nyckel, "");
    else if (varde !== false && varde != null) nod.setAttribute(nyckel, varde);
  }
  for (const b of barn.flat()) {
    if (b == null) continue;
    nod.append(typeof b === "string" || typeof b === "number" ? String(b) : b);
  }
  return nod;
}

function visa(...innehall) {
  // Tomma platser (null) hoppas över. Annars skriver webbläsaren ut ordet "null".
  app.replaceChildren(...innehall.filter((d) => d != null));
  window.scrollTo(0, 0);
  const rubrik = app.querySelector("h2");
  if (rubrik) {
    rubrik.setAttribute("tabindex", "-1");
    rubrik.focus({ preventScroll: true });
  }
}

function formateraBetyg(r) {
  if (typeof r.rating !== "number") return "★ inget betyg";
  const betyg = r.rating.toFixed(1).replace(".", ",");
  return `★ ${betyg} (${r.ratingCount ?? 0} röster)`;
}

function formateraTid(minuter) {
  if (minuter < 60) return `${minuter} min`;
  const h = Math.floor(minuter / 60);
  const m = minuter % 60;
  return m ? `${h} h ${m} min` : `${h} h`;
}

function fakta(r) {
  return el("div", { class: "fakta" },
    el("span", {}, `⏱️ ${formateraTid(r.minutes)}`),
    el("span", { class: "betyg" }, formateraBetyg(r)),
    el("span", {}, `🍽️ ${r.servings} port.`),
    el("span", {}, r.source),
  );
}

// ---------- Räkna om mängder ----------

// Hur fint en mängd avrundas, beroende på enhet och storlek.
function avrundningssteg(varde, enhet) {
  switch (enhet) {
    case "g":
    case "ml":
      return varde < 10 ? 1 : varde < 100 ? 5 : varde < 1000 ? 10 : 50;
    case "kg":
    case "hg":
    case "l":
    case "liter":
    case "cl":
      return varde < 2 ? 0.1 : 0.5;
    case "dl":
    case "msk":
    case "tsk":
    case "krm":
      return varde < 1 ? 0.25 : varde < 10 ? 0.5 : 1;
    case "cm":
      return 1;
    default: // styck, t.ex. "2 gula lökar" eller "1 burk"
      return varde < 5 ? 0.5 : 1;
  }
}

function avrunda(varde, enhet) {
  const steg = avrundningssteg(varde, enhet);
  return Math.max(steg, Math.round(varde / steg) * steg);
}

function formateraTal(t) {
  return String(Number(t.toFixed(2))).replace(".", ",");
}

// Enheter som byter form: "1 klyfta" men "2 klyftor".
const ENHET_PLURAL = {
  klyfta: "klyftor", burk: "burkar", tärning: "tärningar", kruka: "krukor", skiva: "skivor",
  bit: "bitar", påse: "påsar", flaska: "flaskor", ask: "askar", kvist: "kvistar",
  stjälk: "stjälkar", knippe: "knippen", förpackning: "förpackningar", huvud: "huvuden",
};
const ENHET_SINGULAR = Object.fromEntries(Object.entries(ENHET_PLURAL).map(([s, p]) => [p, s]));

function enhetForm(enhet, mangd) {
  if (mangd > 1) return ENHET_PLURAL[enhet] || enhet;
  return ENHET_SINGULAR[enhet] || enhet;
}

// Ingrediensen som text, omräknad med faktorn (t.ex. 0,5 för 4 -> 2 portioner).
function ingrediensText(ing, faktor) {
  if (typeof ing === "string") return ing;
  if (ing.amount == null || faktor === 1) return ing.text;
  const fran = avrunda(ing.amount * faktor, ing.unit);
  const till = ing.amountTo != null ? avrunda(ing.amountTo * faktor, ing.unit) : null;
  let mangd = formateraTal(fran);
  if (till != null && till !== fran) mangd += "–" + formateraTal(till);
  const enhet = enhetForm(ing.unit, till ?? fran);
  return [ing.prefix, mangd, enhet, ing.name].filter(Boolean).join(" ");
}

// Bara vanliga webbadresser får bli länkar (skydd mot t.ex. "javascript:").
function sakerUrl(url) {
  return typeof url === "string" && url.startsWith("https://") ? url : null;
}

// ---------- Filtrering ----------

function hittaForslag() {
  return recept
    .filter((r) => val.kategori === "alla" || r.category === val.kategori)
    .filter((r) => r.minutes < val.tid)
    // Portionsantalet påverkar inte urvalet: recept kan skalas upp eller ner.
    .sort((a, b) => b.rating - a.rating || b.ratingCount - a.ratingCount)
    .slice(0, MAX_FORSLAG);
}

// ---------- Skärmar ----------

function fragaSkarm(steg, rubrik, alternativ, vidVal, tillbaka) {
  visa(
    el("p", { class: "steg" }, `Steg ${steg} av 3`),
    el("h2", {}, rubrik),
    el("div", { class: "val" },
      alternativ.map((a) =>
        el("button", { class: "valknapp", type: "button", onclick: () => vidVal(a.varde) }, a.text)
      )
    ),
    tillbaka ? el("button", { class: "lank-knapp", type: "button", onclick: tillbaka }, "← Tillbaka") : null,
  );
}

function visaKategori() {
  fragaSkarm(1, "Vad vill du äta?", KATEGORIER, (v) => {
    val.kategori = v;
    visaTid();
  });
}

function visaTid() {
  fragaSkarm(2, "Hur mycket tid har du?", TIDER, (v) => {
    val.tid = v;
    visaPortioner();
  }, visaKategori);
}

function visaPortioner() {
  const alt = PORTIONER.map((p) => ({ varde: p, text: `${p} portioner` }));
  fragaSkarm(3, "Hur många portioner?", alt, (v) => {
    val.portioner = v;
    senasteForslag = hittaForslag();
    visaForslag();
  }, visaTid);
}

function borjaOm() {
  val.kategori = val.tid = val.portioner = null;
  senasteForslag = [];
  visaKategori();
}

function visaForslag() {
  const borjaOmKnapp = el("button", { class: "sekundar", type: "button", onclick: borjaOm }, "Börja om");

  if (senasteForslag.length === 0) {
    visa(
      el("h2", {}, "Förslag"),
      el("div", { class: "tom" }, el("p", {}, "Inga träffar, prova mer tid")),
      borjaOmKnapp,
    );
    return;
  }

  visa(
    el("h2", {}, "Förslag"),
    el("p", { class: "hjalp" }, `Ingredienserna räknas om till ${val.portioner} portioner.`),
    el("div", { class: "forslag" },
      senasteForslag.map((r) =>
        el("button", { class: "forslag-kort", type: "button", onclick: () => visaRatt(r) },
          el("span", { class: "titel" }, r.title),
          fakta(r),
        )
      )
    ),
    borjaOmKnapp,
  );
}

function visaRatt(r) {
  const portioner = val.portioner || r.servings;
  const faktor = r.servings ? portioner / r.servings : 1;

  const lista = el("ul", { class: "ingredienser" },
    r.ingredients.map((ing) =>
      el("li", {},
        el("label", {},
          el("input", { type: "checkbox" }),
          el("span", {}, ingrediensText(ing, faktor)),
        )
      )
    )
  );

  const url = sakerUrl(r.url);
  const portionsText = faktor === 1
    ? `Mängder för ${portioner} portioner.`
    : `Mängder omräknade till ${portioner} portioner (receptet är skrivet för ${r.servings}).`;

  visa(
    el("button", { class: "lank-knapp", type: "button", onclick: visaForslag }, "← Tillbaka till förslagen"),
    el("h2", {}, r.title),
    fakta(r),
    el("h3", {}, "Ingredienser"),
    el("p", { class: "hjalp" }, portionsText),
    el("p", { class: "hjalp" }, "Bocka av det du har hemma eller det du har lagt i korgen"),
    lista,
    url ? el("a", {
      class: "knapp primar receptlank",
      href: url,
      target: "_blank",
      rel: "noopener noreferrer",
    }, `Öppna receptet hos ${r.source} ↗`) : null,
  );
}

// ---------- Start ----------

async function start() {
  try {
    const svar = await fetch("data/recipes.json", { cache: "no-cache" });
    if (!svar.ok) throw new Error(`HTTP ${svar.status}`);
    recept = await svar.json();
    visaKategori();
  } catch (fel) {
    console.error(fel);
    visa(
      el("h2", {}, "Kunde inte ladda recepten"),
      el("p", {}, "Kontrollera internetanslutningen och försök igen."),
      el("button", { class: "primar", type: "button", onclick: () => location.reload() }, "Försök igen"),
    );
  }
}

start();
