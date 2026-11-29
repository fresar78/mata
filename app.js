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
  app.replaceChildren(...innehall);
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
    el("p", { class: "hjalp" }, `Du valde ${val.portioner} portioner. Räkna om mängderna i receptet om det är skrivet för ett annat antal.`),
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
  const hemma = new Set();
  const inkopsruta = el("div", { class: "inkop", "aria-live": "polite" });

  function uppdateraInkop() {
    const saknas = r.ingredients.filter((_, i) => !hemma.has(i));
    if (saknas.length === 0) {
      inkopsruta.replaceChildren(el("p", {}, "✅ Du har allt hemma!"));
    } else {
      inkopsruta.replaceChildren(el("ul", {}, saknas.map((ing) => el("li", {}, ing))));
    }
  }

  const lista = el("ul", { class: "ingredienser" },
    r.ingredients.map((ing, i) =>
      el("li", {},
        el("label", {},
          el("input", {
            type: "checkbox",
            onchange: (e) => {
              if (e.target.checked) hemma.add(i);
              else hemma.delete(i);
              uppdateraInkop();
            },
          }),
          el("span", {}, ing),
        )
      )
    )
  );

  uppdateraInkop();

  const url = sakerUrl(r.url);

  visa(
    el("button", { class: "lank-knapp", type: "button", onclick: visaForslag }, "← Tillbaka till förslagen"),
    el("h2", {}, r.title),
    fakta(r),
    el("h3", {}, "Ingredienser"),
    el("p", { class: "hjalp" }, "Bocka i det du har hemma"),
    lista,
    el("h3", {}, "Inköpslista"),
    inkopsruta,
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
