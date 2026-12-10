// Shared helpers: formatting, DOM, tooltip, network filter, chart card, table, charts.
// No library: charts are plain SVG. Colours come from CSS variables, so dark mode follows the page.
const NS = "http://www.w3.org/2000/svg";
function mk(svg, tag, a, kids) {
  const e = svg ? document.createElementNS(NS, tag) : document.createElement(tag);
  for (const [k, v] of Object.entries(a || {})) {
    if (v == null || v === false) continue;
    if (k === "text") e.textContent = v;
    else if (k === "html") e.innerHTML = v;
    else if (k === "tip") e.setAttribute("data-tip", [].concat(v).join("\n"));
    else if (k.startsWith("on")) e.addEventListener(k.slice(2), v);
    else e.setAttribute(k, v === true ? "" : v);
  }
  for (const c of [].concat(kids || [])) if (c != null) e.append(c);
  return e;
}
export const h = (t, a, k) => mk(0, t, a, k);
export const s = (t, a, k) => mk(1, t, a, k);

// ---------- formatting (Romanian) ----------
const nfc = {};
const nf = (d) => (nfc[d] ||= new Intl.NumberFormat("ro-RO", { minimumFractionDigits: d, maximumFractionDigits: d, useGrouping: false }));
const NB = " ";
export const fmt = {
  n: (x) => (x == null ? "–" : String(Math.round(x)).replace(/\B(?=(\d{3})+(?!\d))/g, ".")),
  d: (x, d = 1) => (x == null ? "–" : nf(d).format(x).replace("-", "−")),
  pct: (x, d = 1) => (x == null ? "–" : nf(d).format(x) + NB + "%"),
  sh: (x, d = 0) => (x == null ? "–" : nf(d).format(x * 100) + NB + "%"), // share 0..1
  lei: (x, d = 2) => (x == null ? "–" : nf(d).format(x) + NB + "lei"),
  sg: (x, d = 1) => (x == null ? "–" : (x > 0 ? "+" : x < 0 ? "−" : "") + nf(d).format(Math.abs(x)) + NB + "%"),
};
export const date = (iso) => new Date(iso + "T00:00:00Z");
export const dmy = (iso) => iso.slice(8, 10) + "." + iso.slice(5, 7) + "." + iso.slice(0, 4);
const monF = new Intl.DateTimeFormat("ro-RO", { month: "short", timeZone: "UTC" });
export const mon = (d) => monF.format(d).replace(".", "");
const monL = new Intl.DateTimeFormat("ro-RO", { month: "long", timeZone: "UTC" });
export const monLong = (d) => monL.format(d);
export const NUMW = ["zero", "o", "două", "trei", "patru", "cinci", "șase", "șapte", "opt", "nouă", "zece", "unsprezece", "douăsprezece"];
export const esc = (t) => String(t ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));

// ---------- networks ----------
export const NETS = ["Auchan", "Carrefour", "Cora", "Kaufland", "Lidl", "Mega", "Penny", "Profi", "Supeco"];
export const slug = (n) => n.toLowerCase();
export const netColor = (n) => (NETS.includes(n) ? `var(--n-${slug(n)})` : "var(--b2b)");
export const COPIED = ["Penny", "Lidl", "Kaufland", "Supeco"]; // prices partly copied (Tier A)
// network logos: one helper, keyed by network name. JPEG logos (Profi, Selgros) have a white background: class "w" = white tile in dark mode.
const LOGO = { auchan: "png", carrefour: "png", cora: "png", kaufland: "png", lidl: "png", mega: "png", penny: "png", supeco: "png", profi: "jpg", selgros: "jpg" };
const logoSrc = (n) => `img/retele/${slug(n)}.${LOGO[slug(n)]}`;
export const hasLogo = (n) => !!LOGO[slug(String(n))];
export const logoImg = (n) => h("img", { class: "nlogo" + (LOGO[slug(n)] === "jpg" ? " w" : ""), src: logoSrc(n), alt: "", width: 18, height: 18, loading: "lazy" });
// SVG label with logo: draws logo + text; returns the text x offset used (labels keep the text name for screen readers)
const LG = 22;
export function netLabel(g, name, x, y, cls) {
  if (!hasLogo(name)) return null;
  g.append(s("rect", { x, y: y - 14, width: 18, height: 18, rx: 3, class: "nlogo-bg" + (LOGO[slug(name)] === "jpg" ? " w" : "") }),
    s("image", { href: logoSrc(name), x, y: y - 14, width: 18, height: 18, preserveAspectRatio: "xMidYMid meet" }));
  return x + LG;
}

// ---------- data ----------
export async function get(name) {
  const r = await fetch("data/" + name + ".json", { cache: "no-cache" });   // revalidate: new data shows at once (304 when unchanged)
  if (!r.ok) throw new Error(name + ": " + r.status);
  return r.json();
}
export function fail(e) {
  console.error(e);
  document.querySelector("main").prepend(h("p", { class: "err", text: "Datele nu s-au încărcat: " + e.message }));
}

// ---------- tooltip ----------
const tipEl = h("div", { id: "tip", role: "tooltip" });
export function showTip(lines, x, y) {
  tipEl.replaceChildren(...[].concat(lines).map((l, i) => (i ? h("div", { text: l }) : h("b", { text: l }))));
  tipEl.style.display = "block";
  const r = tipEl.getBoundingClientRect();
  tipEl.style.left = Math.max(4, Math.min(x + 12, innerWidth - r.width - 4)) + "px";
  tipEl.style.top = (y + 16 + r.height > innerHeight ? y - r.height - 12 : y + 16) + "px";
}
export const hideTip = () => { tipEl.style.display = "none"; };
function pointerTip(e) {
  const t = e.target.closest?.("[data-tip]");
  if (t) showTip(t.getAttribute("data-tip").split("\n"), e.clientX, e.clientY);
  else if (!e.target.closest?.(".ov")) hideTip();
}
document.addEventListener("pointermove", (e) => { if (e.pointerType !== "touch") pointerTip(e); });
document.addEventListener("pointerdown", pointerTip);
document.addEventListener("scroll", hideTip, { passive: true });

// ---------- network selection (URL hash #r=penny,mega) ----------
export const sel = new Set();
const readHash = () => {
  sel.clear();
  const m = /(?:^|[#&])r=([^&]*)/.exec(location.hash);
  if (m) m[1].split(",").forEach((x) => { const n = NETS.find((q) => slug(q) === x); if (n) sel.add(n); });
};
export function applySel() {
  for (const e of document.querySelectorAll("[data-net]")) e.classList.toggle("dim", sel.size > 0 && !sel.has(e.dataset.net));
  for (const c of document.querySelectorAll(".chips")) {
    c.classList.toggle("has", sel.size > 0);
    for (const b of c.querySelectorAll("button[data-n]")) b.setAttribute("aria-pressed", sel.has(b.dataset.n));
  }
}
const setHash = () => history.replaceState(null, "", sel.size ? "#r=" + [...sel].map(slug).join(",") : location.pathname + location.search);
export function chipRow() {
  const row = h("div", { class: "chips", role: "group", "aria-label": "Alege rețelele" });
  row.append(h("button", { class: "chip all", type: "button", text: "Toate rețelele", onclick: () => { sel.clear(); setHash(); applySel(); } }));
  for (const n of NETS) {
    row.append(h("button", { class: "chip", type: "button", "data-n": n, "aria-pressed": "false", onclick: () => { sel.has(n) ? sel.delete(n) : sel.add(n); setHash(); applySel(); } },
      [h("i", { style: `background:${netColor(n)}` }), logoImg(n), n]));
  }
  return row;
}
// hover on a mark highlights it inside its own chart only
document.addEventListener("pointerover", (e) => {
  const t = e.target.closest?.("svg [data-net]"); if (!t) return;
  const svg = t.ownerSVGElement; if (!svg) return;
  for (const o of svg.querySelectorAll("[data-net]")) o.classList.toggle("hd", o.dataset.net !== t.dataset.net);
});
document.addEventListener("pointerout", (e) => {
  const t = e.target.closest?.("svg [data-net]"); if (!t || !t.ownerSVGElement) return;
  for (const o of t.ownerSVGElement.querySelectorAll(".hd")) o.classList.remove("hd");
});

// ---------- page shell ----------
// Site name: one constant. The brand and every page title use it (the static <title> tags only serve clients without JS).
export const SITE = "Prețuri în supermarketuri";
// Tab nav: row 1 = brand + section tabs + date; row 2 = the pages of the active section (only when it has more than one page)
const SECTIONS = [
  ["Sinteză", [["index.html", "Sinteză"]]],
  ["Prețuri", [["cost.html", "Evoluție"], ["promotii.html", "Promoții reale"], ["variabilitate.html", "Schimbări și promoții"]]],
  ["Produse", [["produse.html", "Caută"], ["explorator.html", "Explorator"], ["populare.html", "Populare"], ["marci.html", "Mărci"]]],
  ["Rețele și magazine", [["retele.html", "Rețele"], ["magazine.html", "Magazine"], ["geografie.html", "Geografie"], ["locatii.html", "Unde sunt magazinele"], ["localitate.html", "Localitatea mea"], ["disponibilitate.html", "Disponibilitate"]]],
  ["Metodă", [["metodologie.html", "Metodă și date"]]],
];
export const META = {};
export async function boot() {
  try { Object.assign(META, await get("meta")); } catch (e) { console.error(e); }
  readHash(); addEventListener("hashchange", () => { readHash(); applySel(); });
  const here = { "produs.html": "produse.html", "brand.html": "explorator.html" }[location.pathname.split("/").pop()] || location.pathname.split("/").pop() || "index.html";
  const top = document.querySelector("header.top"), secE = SECTIONS.find(([, pg]) => pg.some(([f]) => f === here)), sec = secE ? secE[1] : null;
  const t0 = document.title.split(" · ")[0];
  document.title = here === "index.html" ? SITE : t0 + " · " + SITE;
  const tabs = h("nav", { class: "tabs", "aria-label": "Secțiuni" }, SECTIONS.map(([t, pg]) => h("a", { href: pg[0][0], ...(sec === pg ? { "aria-current": sec.length > 1 ? "true" : "page" } : {}), text: t })));
  const sub = sec && sec.length > 1 ? h("nav", { class: "sub", "aria-label": "Pagini" }, sec.map(([f, t]) => h("a", { href: f, ...(f === here ? { "aria-current": "page" } : {}), text: t }))) : null;
  top.classList.toggle("has-sub", !!sub);
  top.append(h("div", { class: "bar1" }, h("div", { class: "wrap l1" }, [
    h("span", { class: "id" }, [h("a", { class: "brand", href: "index.html", text: SITE }), h("a", { class: "beta", href: "metodologie.html", title: "Proiect experimental, în testare. Datele sunt în curs de verificare.", text: "experimental" })]),
    tabs,
    h("span", { class: "upto" }, META.last_day ? [h("span", { class: "upl", text: "Date până la " }), dmy(META.last_day)] : [])])),
    ...(sub ? [h("div", { class: "bar2" }, h("div", { class: "wrap" }, sub))] : []));
  // phone: the tab strips scroll sideways; show the active tab
  for (const n of [tabs, sub]) { const a = n?.querySelector("[aria-current]"), r = a ? a.offsetLeft - n.offsetLeft + a.offsetWidth + 32 : 0; if (a && r > n.clientWidth) n.scrollLeft = r - n.clientWidth; }
  document.querySelector("main").classList.add("wrap");
  document.getElementById("foot").append(h("div", { class: "wrap" }, [h("p", { class: "disclaimer", text: "Proiect experimental (demonstrație), în testare. Datele sunt în curs de verificare și pot conține erori." }), h("p", {}, [
    "Sursa: ", h("a", { href: "https://monitorulpreturilor.info", text: "monitorulpreturilor.info" }),
    ` · ultima zi cu date: ${META.last_day ? dmy(META.last_day) : "–"} · construit la ${META.built_at ? dmy(META.built_at.slice(0, 10)) : "–"}`,
    META.limit_products ? " · EȘANTION" : ""]),
    h("p", { class: "links" }, [h("a", { href: "https://gov2.ro", text: "gov2.ro" }), " · ",
      h("a", { href: "https://github.com/gov2-ro/monitorulpreturilor" }, [s("svg", { width: 16, height: 16, viewBox: "0 0 16 16", "aria-hidden": "true", style: "vertical-align:-3px;margin-right:4px;fill:currentColor" },
        s("path", { d: "M8 0C3.58 0 0 3.58 0 8c0 3.54 2.29 6.53 5.47 7.59.4.07.55-.17.55-.38 0-.19-.01-.82-.01-1.49-2.01.37-2.53-.49-2.69-.94-.09-.23-.48-.94-.82-1.13-.28-.15-.68-.52-.01-.53.63-.01 1.08.58 1.23.82.72 1.21 1.87.87 2.33.66.07-.52.28-.87.51-1.07-1.78-.2-3.64-.89-3.64-3.95 0-.87.31-1.59.82-2.15-.08-.2-.36-1.02.08-2.12 0 0 .67-.21 2.2.82.64-.18 1.32-.27 2-.27s1.36.09 2 .27c1.53-1.04 2.2-.82 2.2-.82.44 1.1.16 1.92.08 2.12.51.56.82 1.27.82 2.15 0 3.07-1.87 3.75-3.65 3.95.29.25.54.73.54 1.48 0 1.07-.01 1.93-.01 2.2 0 .21.15.46.55.38A8.01 8.01 0 0 0 16 8c0-4.42-3.58-8-8-8z" })), "cod sursă"])])]));
  // shared hatch pattern for SVG (same geometry as the CSS hatch)
  document.body.append(tipEl, s("svg", { width: 0, height: 0, style: "position:absolute", "aria-hidden": "true" },
    s("defs", {}, s("pattern", { id: "hatch", width: 6, height: 6, patternUnits: "userSpaceOnUse", patternTransform: "rotate(-45)" },
      s("line", { x1: 0, y1: 0, x2: 0, y2: 6, stroke: "var(--axis)", "stroke-width": 1 })))));
  return META;
}
export function opener(h1html, lead) {
  return h("div", { class: "opener" }, [h("h1", { html: h1html }), lead ? h("p", { html: lead }) : null]);
}
export function callout(strong, text, cls = "") { return h("div", { class: "callout " + cls }, [h("b", { text: strong + " " }), text]); }
export function kpi(label, value, ctx) {
  // value like "96,7" or "+0,9 %": digits before the comma big, decimals and unit small
  const m = /^([^,\s]*)(,\d+)?\s?(.*)$/.exec(value);
  return h("div", { class: "kpi" }, [h("div", { class: "k", text: label }),
    h("div", { class: "v" + (m[1].length > 6 ? " long" : "") }, [m[1], m[2] ? h("small", { text: m[2] }) : null, m[3] ? h("small", { text: NB + m[3] }) : null]),
    h("div", { class: "c", text: ctx })]);
}
export function section(title, ...kids) { return h("section", {}, [h("h2", { text: title }), ...kids]); }

// ---------- table ----------
// cols: [header, fn(row) -> html, "n" for numeric]; row._hatch marks partly copied prices
export function table(rows, cols, { limit = 0, hatchCol = 0 } = {}) {
  const t = h("table", {}, [
    h("thead", {}, h("tr", {}, cols.map((c) => h("th", { class: c[2] || "", text: c[0] })))),
    h("tbody", {}, rows.map((r, i) => h("tr", limit && i >= limit ? { hidden: true } : {},
      cols.map((c, j) => h("td", { class: (c[2] || "") + (r._hatch && j === hatchCol ? " hc" : "") + (r._low && j > 0 ? " low" : ""), html: r._hatch && j === hatchCol ? `<span>${c[1](r)}</span>` : c[1](r) }))))),
  ]);
  for (const td of t.querySelectorAll("tbody td")) { const n = td.textContent.replace(/\s*\*$/, "").trim(); if (hasLogo(n)) td.prepend(logoImg(n)); }
  const w = h("div", { class: "tw" }, t);
  if (limit && rows.length > limit) {
    const b = h("button", { class: "btn more", type: "button", text: `Arată toate (${rows.length})` });
    b.onclick = () => {
      const open = b.dataset.open !== "1"; b.dataset.open = open ? "1" : "";
      t.querySelectorAll("tbody tr").forEach((tr, i) => { if (i >= limit) tr.hidden = !open; });
      b.textContent = open ? "Arată mai puține" : `Arată toate (${rows.length})`;
    };
    return h("div", {}, [w, b]);
  }
  return w;
}

// ---------- chart card ----------
const redraws = [];
let lastW = innerWidth, tmr;
addEventListener("resize", () => {
  if (innerWidth === lastW) return;
  lastW = innerWidth; clearTimeout(tmr);
  tmr = setTimeout(() => { hideTip(); redraws.forEach((f) => f()); applySel(); }, 150);
});
// o: {title, take, foot, controls:[nodes], callout:node, draw(host,w), tableNode}
export function chartCard(parent, o) {
  const plot = h("div", { class: "plot" });
  const take = o.take != null ? h("p", { class: "take", html: o.take }) : null;
  const foot = h("p", { class: "foot", html: o.foot || "" });
  const fig = h("figure", { class: "cc" }, [
    h("h3", { text: o.title }), take, o.callout || null,
    o.controls ? h("div", { class: "ctl" }, o.controls) : null,
    plot, foot,
    o.tableNode ? h("details", {}, [h("summary", { text: "Vezi datele ca tabel" }), o.tableNode]) : null]);
  parent.append(fig);
  const redraw = () => { plot.replaceChildren(); o.draw(plot, Math.floor(plot.clientWidth || 300)); applySel(); };
  redraws.push(redraw); redraw();
  return { fig, plot, redraw, setTake: (t) => take && (take.innerHTML = t), setFoot: (t) => (foot.innerHTML = t) };
}

// ---------- scales & ticks ----------
export const lin = (d0, d1, r0, r1) => (v) => r0 + ((v - d0) / (d1 - d0 || 1)) * (r1 - r0);
export function niceTicks(lo, hi, max = 5) {
  const raw = (hi - lo) / Math.max(1, max - 1), p = 10 ** Math.floor(Math.log10(raw || 1));
  const step = [1, 2, 5, 10].map((m) => m * p).find((x) => x >= raw) || p * 10;
  const out = []; for (let v = Math.ceil(lo / step - 1e-9) * step; v <= hi + 1e-9; v += step) out.push(+v.toFixed(10));
  return out;
}
const txt = (x, y, t, cls = "", a = {}) => s("text", { x, y, class: cls, ...a, text: t });

// y domain for index series: 98..104 by default; widen symmetrically around 100, never clip
export function dom100(vals) {
  const v = vals.filter((x) => x != null); let lo = 98, hi = 104;
  if (v.length && (Math.min(...v) < lo || Math.max(...v) > hi)) { const m = Math.ceil(Math.max(100 - Math.min(...v), Math.max(...v) - 100)); lo = 100 - m; hi = 100 + m; }
  return [lo, hi];
}

// ---------- time line chart ----------
// o: {x:[ms], series:[{v,n,low,color,net,muted,name}], h, domain, hatchTo(ms), hatch:[[ms,ms]] (gaps: hatched, dashed link), end:true, compact, zero, fmtV, ref, yFmt}
export function lineChart(host, w, o) {
  const phone = w < 640, H = o.h || 260;
  const fv = o.fmtV || ((v) => fmt.d(v, 1));
  const prim = [...o.series].reverse().find((q) => !q.muted) || o.series[0];
  const m = { l: 30, r: 8, t: 8, b: 26 };
  const all = o.series.flatMap((q) => q.v).filter((v) => v != null);
  m.r = o.end ? 22 + 8.2 * Math.max(...o.series.filter((q) => !q.muted).map((q) => fv(q.v.filter((x) => x != null).at(-1)).length)) : 8;
  let dom = o.domain || (o.zero ? [0, Math.max(...all) * 1.15] : dom100(all));
  const yt = niceTicks(dom[0], dom[1], o.compact ? 3 : 5), yd = yt[1] - yt[0] < 1 ? 1 : 0;
  const yl = (v) => (v === 0 ? "0" : dom[1] >= 1e6 ? fmt.d(v / 1e6, 0) + " mil." : dom[1] >= 1e4 ? fmt.d(v / 1e3, 0) + " mii" : fmt.d(v, yd)), yw = Math.max(...yt.map((v) => yl(v).length));
  m.l = Math.max(30, yw * 7 + 12);
  const fi = o.x.findIndex((_, i) => o.series.some((q) => q.v[i] != null));
  const x0 = o.x[fi], x1 = o.x[o.x.length - 1];
  const X = lin(x0, x1, m.l, w - m.r), Y = lin(dom[0], dom[1], H - m.b, m.t);
  const svg = s("svg", { width: w, height: H, viewBox: `0 0 ${w} ${H}`, role: "img", "aria-label": o.label || "" });
  // hatch band: weaker data
  if (o.hatchTo && o.hatchTo > x0) {
    const xe = X(Math.min(o.hatchTo, x1));
    svg.append(s("rect", { x: m.l, y: m.t, width: Math.max(0, xe - m.l), height: H - m.b - m.t, fill: "url(#hatch)", opacity: 0.55 }));
    const bw = xe - m.l, lab = o.compact ? "" : bw > 190 ? "acoperire redusă a colectării" : bw > 110 && !o.compact ? "acoperire redusă" : "";
    if (lab) svg.append(s("rect", { x: m.l + 6, y: m.t + 4, width: lab.length * 6.4 + 8, height: 18, fill: "var(--surface)" }), txt(m.l + 10, m.t + 17, lab, "lbl"));
  }
  for (const [g0, g1] of o.hatch || []) {
    if (g1 <= x0 || g0 >= x1) continue;
    const xa = X(Math.max(g0, x0)), xb = X(Math.min(g1, x1));
    svg.append(s("rect", { x: xa, y: m.t, width: Math.max(0, xb - xa), height: H - m.b - m.t, fill: "url(#hatch)", opacity: 0.55 }));
    if (!o.compact && xb - xa > 150) svg.append(s("rect", { x: xa + 6, y: m.t + 4, width: 138, height: 18, fill: "var(--surface)" }), txt(xa + 10, m.t + 17, "lipsesc date", "lbl"));
  }
  // y grid
  for (const v of yt) svg.append(s("line", { x1: m.l, x2: w - m.r, y1: Y(v), y2: Y(v), class: "grid" }), txt(m.l - 6, Y(v) + 4, yl(v), "tk", { "text-anchor": "end" }));
  if (!o.zero && !o.noRef && dom[0] < 100 && dom[1] > 100) svg.append(s("line", { x1: m.l, x2: w - m.r, y1: Y(100), y2: Y(100), class: "axl" }));
  svg.append(s("line", { x1: m.l, x2: w - m.r, y1: H - m.b, y2: H - m.b, class: "axl" }));
  // x ticks: first of month, at most 4 on a phone
  const ticks = []; const d0 = new Date(x0);
  for (let d = new Date(Date.UTC(d0.getUTCFullYear(), d0.getUTCMonth() + 1, 1)); d.getTime() <= x1; d = new Date(Date.UTC(d.getUTCFullYear(), d.getUTCMonth() + 1, 1))) ticks.push(new Date(d));
  const k = Math.ceil(ticks.length / (phone || o.compact ? 4 : 9));
  ticks.forEach((d, i) => { if (i % k === 0) svg.append(txt(X(d.getTime()), H - 6, mon(d), "tk", { "text-anchor": "middle" })); });
  // lines
  for (const q of o.series) {
    let d = "", dd = "", prev = -1;
    const stroke = q.muted ? "var(--muted-series)" : q.color || "var(--ink)", sw = q.muted ? 1.5 : 2;
    q.v.forEach((v, i) => {
      if (v == null) { return; }
      const px = X(o.x[i]).toFixed(1) + " " + Y(v).toFixed(1);
      d += (prev >= 0 && prev === i - 1 ? "L" : "M") + px;
      if (prev >= 0 && prev < i - 1 && (o.hatch || []).some(([g0, g1]) => o.x[prev] <= g0 && o.x[i] >= g1)) dd += "M" + X(o.x[prev]).toFixed(1) + " " + Y(q.v[prev]).toFixed(1) + "L" + px;
      prev = i;
    });
    svg.append(s("path", { d, class: "ln", stroke, "stroke-width": sw, "data-net": q.net }));
    if (dd) svg.append(s("path", { d: dd, class: "ln", stroke, "stroke-width": sw, "stroke-dasharray": "4 3", "data-net": q.net }));
  }
  const ri = [...prim.v].reverse().findIndex((v) => v != null), last = prim.v.length - 1 - ri;
  if (ri >= 0) {
    const lx = X(o.x[last]), ly = Y(prim.v[last]);
    svg.append(s("circle", { cx: lx, cy: ly, r: 4, fill: prim.color || "var(--ink)", stroke: "var(--surface)", "stroke-width": 2 }));
    if (o.end) svg.append(txt(lx + 8, ly + 5, fv(prim.v[last]), "val"));
  }
  // crosshair + tip, snapped to the nearest week
  const cross = s("line", { y1: m.t, y2: H - m.b, stroke: "var(--ink)", "stroke-width": 1, visibility: "hidden" });
  const dot = s("circle", { r: 4, fill: "var(--ink)", visibility: "hidden" });
  const valid = o.x.map((_, i) => i).filter((i) => prim.v[i] != null);
  const ov = s("rect", { class: "ov", x: m.l, y: m.t, width: w - m.l - m.r, height: H - m.t - m.b });
  const at = (e) => {
    if (!valid.length) return;
    const r = svg.getBoundingClientRect(), px = e.clientX - r.left;
    const i = valid.reduce((b, j) => (Math.abs(X(o.x[j]) - px) < Math.abs(X(o.x[b]) - px) ? j : b), valid[0]);
    cross.setAttribute("x1", X(o.x[i])); cross.setAttribute("x2", X(o.x[i])); cross.setAttribute("visibility", "visible");
    dot.setAttribute("cx", X(o.x[i])); dot.setAttribute("cy", Y(prim.v[i])); dot.setAttribute("visibility", "visible");
    const lines = [dmy(new Date(o.x[i]).toISOString().slice(0, 10)), (prim.name ? prim.name + ": " : "") + fv(prim.v[i])];
    if (prim.n) lines.push("n = " + fmt.n(prim.n[i]));
    if ((o.hatchTo && o.x[i] < o.hatchTo) || prim.low?.[i]) lines.push("acoperire redusă");
    showTip(lines, e.clientX, e.clientY);
  };
  const off = () => { cross.setAttribute("visibility", "hidden"); dot.setAttribute("visibility", "hidden"); hideTip(); };
  ov.addEventListener("pointermove", at); ov.addEventListener("pointerdown", at); ov.addEventListener("pointerleave", off);
  svg.append(cross, dot, ov);
  host.append(svg);
  return svg;
}

// 3x3 small multiples (2 columns on a phone). items: [{net,title,value,series:[...]}]
export function smallMultiples(host, w, o) {
  const cols = w < 640 ? 2 : o.cols || 3, gap = 16, pw = Math.floor((w - gap * (cols - 1)) / cols);
  const grid = h("div", { class: "grid-sm", style: `grid-template-columns:repeat(${cols},${pw}px)` });
  host.append(grid);
  for (const it of o.items) {
    const p = h("div", { class: "mini", "data-net": it.net }, [h("h4", {}, [h("span", { class: "lbl", style: "color:var(--ink)", text: it.title }), h("span", { text: it.value || "" })])]);
    grid.append(p);
    lineChart(p, pw, { ...o.opts, series: it.series, compact: true, h: o.h || 150, x: o.x, domain: it.domain || o.domain, zero: o.zero, hatchTo: o.hatchTo, hatch: o.hatch, end: false, fmtV: it.fmtV || o.opts?.fmtV });
  }
}

// ---------- dot plot: one row per item ----------
// rows [{name,key?,v,v2?,n?,tip,color,star}], o {domain, ref:{v,label}, fmtV, showN, rowH, unit}
export function dotPlot(host, w, o) {
  const phone = w < 640, two = phone && o.showN, rowH = two ? 38 : o.rowH || 28, anyLow = o.rows.some((r) => r.low);
  const lw = (o.labelW || (phone ? 76 : 100)) + (o.rows.some((r) => hasLogo(r.name)) ? LG : 0), rw = o.noValue ? 6 : phone ? 50 : o.showN ? 124 + (anyLow ? 64 : 0) : 62, top = o.ref?.label ? 18 : 6, bot = 22;
  const H = top + o.rows.length * rowH + bot, [d0, d1] = o.domain, X = lin(d0, d1, lw, w - rw);
  const fv = o.fmtV || ((v) => fmt.d(v, 1));
  const svg = s("svg", { width: w, height: H, viewBox: `0 0 ${w} ${H}`, role: "img", "aria-label": o.label || "" });
  for (const v of niceTicks(d0, d1, phone ? 4 : 6)) svg.append(s("line", { x1: X(v), x2: X(v), y1: top, y2: H - bot, class: "grid" }), txt(X(v), H - 6, (o.tickFmt || ((z) => fmt.d(z, 0)))(v), "tk", { "text-anchor": "middle" }));
  if (o.ref) svg.append(s("line", { x1: X(o.ref.v), x2: X(o.ref.v), y1: top - 4, y2: H - bot, stroke: "var(--ink-2)", "stroke-width": 1 }),
    o.ref.label ? txt(X(o.ref.v), 11, o.ref.label, "", { "text-anchor": "middle" }) : null);
  o.rows.forEach((r, i) => {
    const y = top + i * rowH + rowH / 2, g = s("g", { "data-net": r.net || (NETS.includes(r.name) ? r.name : null), class: r.low || isFrozen(r.name) ? "low" : null });
    g.append(s("rect", { x: 0, y: y - rowH / 2, width: w, height: rowH, fill: "transparent", tip: r.tip }));
    const ly = two ? y - 3 : y + 5, lx = netLabel(g, r.name, 0, ly);
    g.append(txt(lx || 0, ly, r.name + (r.star ? " *" : ""), "lbl"));
    if (two && r.n != null) g.append(txt(0, y + 13, "n = " + fmt.n(r.n) + (r.low ? " · date puține" : "")));
    if (r.v != null) {
      if (r.v2 != null) g.append(s("line", { x1: X(r.v), x2: X(r.v2), y1: y, y2: y, stroke: "var(--axis)", "stroke-width": 2 }),
        s("circle", { cx: X(r.v2), cy: y, r: 5, fill: "var(--surface)", stroke: r.color || "var(--ink)", "stroke-width": 2 }));
      g.append(s("circle", isFrozen(r.name) ? { cx: X(r.v), cy: y, r: 5.5, fill: "var(--surface)", stroke: r.color || "var(--ink)", "stroke-width": 2 } : { cx: X(r.v), cy: y, r: 6, fill: r.color || "var(--ink)", stroke: "var(--surface)", "stroke-width": 1.5 }));
      if (!o.noValue) {
        g.append(txt(w - rw + 10, y + 5, fv(r.v), "val"));
        if (!two && o.showN && r.n != null) g.append(txt(w - rw + 56, y + 5, "n = " + fmt.n(r.n) + (r.low ? " · date puține" : "")));
      }
    } else g.append(txt(X((d0 + d1) / 2), y + 5, r.empty || "date insuficiente", "", { "text-anchor": "middle" }));
    svg.append(g);
  });
  host.append(svg); return svg;
}

// ---------- stacked rows (fractions) ----------
// rows [{name,star,segs:[{v,fill,tx,tip}],right,net}], o {mid, legend:[{fill,label}], rowH}
export function stackRows(host, w, o) {
  const phone = w < 640, rowH = o.rowH || 30, lw = (o.labelW || (phone ? 78 : 100)) + (o.rows.some((r) => hasLogo(r.name)) ? LG : 0), rw = o.rightW ?? (phone ? 60 : 90), top = o.mid ? 14 : 4, H = top + o.rows.length * rowH + 4;
  if (o.legend) host.append(h("div", { class: "chips", style: "margin-bottom:8px" }, o.legend.map((l) => h("span", { class: "chip", style: "cursor:default;height:28px" }, [h("i", { style: `background:${l.fill}` }), l.label]))));
  const X = lin(0, 1, lw, w - rw), svg = s("svg", { width: w, height: H, viewBox: `0 0 ${w} ${H}`, role: "img", "aria-label": o.label || "" });
  o.rows.forEach((r, i) => {
    const y = top + i * rowH, g = s("g", { "data-net": r.net || (NETS.includes(r.name) ? r.name : null) });
    const lx = netLabel(g, r.name, 0, y + rowH / 2 + 4);
    g.append(txt(lx || 0, y + rowH / 2 + 4, r.name + (r.star ? " *" : ""), "lbl"));
    let acc = 0;
    for (const sg of r.segs) {
      const x = X(acc), wd = X(acc + sg.v) - x; acc += sg.v;
      if (wd <= 0) continue;
      g.append(s("rect", { x: x + 1, y: y + 4, width: Math.max(0, wd - 2), height: rowH - 8, fill: sg.fill, tip: sg.tip }));
      if (wd > 40) g.append(s("text", { x: x + wd / 2, y: y + rowH / 2 + 4, "text-anchor": "middle", style: `fill:${sg.tx || "var(--ink)"}`, text: fmt.sh(sg.v, 0) }));
    }
    if (r.right) g.append(txt(w - rw + 8, y + rowH / 2 + 4, r.right, "lbl"));
    svg.append(g);
  });
  if (o.mid) svg.append(s("line", { x1: X(o.mid), x2: X(o.mid), y1: top - 4, y2: H, stroke: "var(--ink)", "stroke-width": 1 }), txt(X(o.mid), 9, o.midLabel || "", "", { "text-anchor": "middle" }));
  host.append(svg); return svg;
}

// ---------- horizontal bars (one ink colour: the value is not an identity) ----------
export function barRows(host, w, o) {
  const phone = w < 640, lw = (phone ? 78 : 100) + (o.rows.some((r) => hasLogo(r.name)) ? LG : 0), rw = 56, rowH = 28, H = o.rows.length * rowH + 22;
  const X = lin(0, o.max, lw, w - rw), svg = s("svg", { width: w, height: H, viewBox: `0 0 ${w} ${H}`, role: "img", "aria-label": o.label || "" });
  for (const v of niceTicks(0, o.max, phone ? 4 : 6)) svg.append(s("line", { x1: X(v), x2: X(v), y1: 0, y2: H - 22, class: "grid" }), txt(X(v), H - 6, o.tickFmt ? o.tickFmt(v) : fmt.d(v, 1), "tk", { "text-anchor": "middle" }));
  o.rows.forEach((r, i) => {
    const y = i * rowH, g = s("g", { "data-net": NETS.includes(r.name) ? r.name : null });
    const lx = netLabel(g, r.name, 0, y + 18);
    g.append(s("rect", { x: 0, y, width: w, height: rowH, fill: "transparent", tip: r.tip }), txt(lx || 0, y + 18, r.name, "lbl"),
      s("rect", { x: lw, y: y + 5, width: Math.max(1, X(r.v) - lw), height: 18, rx: 0, fill: "var(--ink)", opacity: 0.8 }),
      txt(X(r.v) + 6, y + 19, o.fmtV(r.v), "val"));
    svg.append(g);
  });
  host.append(svg); return svg;
}

// ---------- heatmap (diverging fill around 0; cell text stays --ink) ----------
export const mix = (v, scale) => { const t = Math.max(-1, Math.min(1, v / scale)), k = Math.round(Math.abs(t) * 80); return `color-mix(in srgb, var(${t >= 0 ? "--div-hi" : "--div-lo"}) ${k}%, var(--div-mid))`; };
// generic heatmap: cell(i,j) -> {text,fill,hatch,tip} | null
export function heat(host, w, o) {
  const lw = o.lw, top = 24, ch = 30, cw = (w - lw) / o.cols.length, H = top + o.rows.length * ch + 2;
  const svg = s("svg", { width: w, height: H, viewBox: `0 0 ${w} ${H}`, role: "img", "aria-label": o.label });
  o.cols.forEach((c, j) => svg.append(txt(lw + cw * (j + 0.5), 15, c, "lbl", { "text-anchor": "middle" })));
  o.rows.forEach((r, i) => {
    svg.append(txt(0, top + i * ch + ch / 2 + 4, r, "lbl"));
    o.cols.forEach((_, j) => {
      const c = o.cell(i, j); if (!c) return;
      const x = lw + cw * j, y = top + i * ch, g = s("g", { tip: c.tip });
      g.append(s("rect", { x: x + 1, y: y + 1, width: cw - 2, height: ch - 2, style: `fill:${c.fill}` }));
      if (c.hatch) g.append(s("rect", { x: x + 1, y: y + 1, width: cw - 2, height: ch - 2, fill: "url(#hatch)" }));
      g.append(txt(x + cw / 2, y + ch / 2 + 4, c.text, "tk hv", { "text-anchor": "middle" }));
      svg.append(g);
    });
  });
  host.append(svg);
}
// o: {label (aria-label; without it the svg is aria-hidden), end: fmt(v) prints the last value, hatch: hatch the gaps}
export function sparkline(vals, wd = 80, ht = 20, o = {}) {
  const pts = vals.map((y, i) => [i, y]).filter((p) => p[1] != null);
  if (pts.length < 2) return "";
  const lo = Math.min(...pts.map((p) => p[1])), hi = Math.max(...pts.map((p) => p[1]));
  const l = pts[pts.length - 1], ev = o.end ? o.end(l[1]) : "", rw = ev ? ev.length * 7.5 + 8 : 0;
  const X = lin(0, vals.length - 1, 2, wd - 4 - rw), Y = lin(lo, hi === lo ? lo + 1 : hi, ht - 3, 3);
  const xy = (p) => X(p[0]).toFixed(1) + " " + Y(p[1]).toFixed(1);
  let d = "", dd = "", hr = "";   // solid path breaks at a missing value; a dashed segment bridges the gap
  pts.forEach((p, i) => { const q = pts[i - 1]; if (q && p[0] > q[0] + 1) { d += "M" + xy(p); dd += "M" + xy(q) + "L" + xy(p);
    if (o.hatch) hr += `<rect x="${X(q[0]).toFixed(1)}" y="0" width="${(X(p[0]) - X(q[0])).toFixed(1)}" height="${ht}" fill="url(#hatch)" opacity="0.55"/>`; } else d += (i ? "L" : "M") + xy(p); });
  const a = o.label ? `role="img" aria-label="${esc(o.label)}"` : `aria-hidden="true"`;
  return `<svg width="${wd}" height="${ht}" viewBox="0 0 ${wd} ${ht}" ${a}>${hr}<path d="${d}" fill="none" stroke="var(--ink)" stroke-width="1.5"/>${dd ? `<path d="${dd}" fill="none" stroke="var(--ink)" stroke-width="1.5" stroke-dasharray="3 2" opacity="0.6"/>` : ""}<circle cx="${X(l[0]).toFixed(1)}" cy="${Y(l[1]).toFixed(1)}" r="2.5" fill="var(--ink)"/>${ev ? `<text x="${(X(l[0]) + 7).toFixed(1)}" y="${(Y(l[1]) + 4.5).toFixed(1)}" class="val" style="font-size:13px">${esc(ev)}</text>` : ""}</svg>`;
}
export const select = (id, opts, label) => {
  const el = h("select", { id }, opts.map(([v, t]) => h("option", { value: v, text: t })));
  return [h("label", { class: "sel" }, [label, el]), el];
};

// ---------- shared derivations (every sentence comes from the JSON) ----------
export const lowUntil = () => META.low_coverage_until || "2026-09-28";
// gaps of the weekly index (cost.json): spans in ms for lineChart, text for titles and the data box
export const gapSpans = (c) => (c.gaps || []).map((g) => [date(g.from).getTime(), date(g.to).getTime()]);
export const gapText = (c) => (c.gaps || []).map((g) => { const a = date(g.from), b = date(g.to), m0 = new Date(a.getTime() + 7 * 864e5), m1 = new Date(b.getTime() - 7 * 864e5); return `${mon(m0)}–${mon(m1)}`; }).join(", ");
export const period = (a, b) => (a.slice(0, 7) === b.slice(0, 7) ? `${+a.slice(8)}–${dmy(b)}` : `${dmy(a).slice(0, 5)}–${dmy(b)}`);
export const rng = (arr) => `${fmt.n(Math.min(...arr))}–${fmt.n(Math.max(...arr))}`;
export function idxInfo(cost, id = "all") {
  const q = cost.series.find((z) => z.id === id), x = cost.weeks.map((d) => date(d).getTime());
  const b = cost.weeks.indexOf(cost.base_week), iF = b >= 0 && q.v[b] != null ? b : q.v.findIndex((v) => v != null), iL = q.v.length - 1 - [...q.v].reverse().findIndex((v) => v != null);
  const ms = (x[iL] - x[iF]) / 864e5 / 30.44;
  return { q, x, iF, iL, first: cost.weeks[iF], last: cost.weeks[iL], change: q.v[iL] / q.v[iF] * 100 - 100, last_v: q.v[iL], months: Math.round(ms),
    ns: q.n.filter((n, i) => i >= iF && q.v[i] != null) };
}
// network level rows for the dot plot: dot = median of ratios (headline), ring = geometric mean
export function levelRows(ret) {
  const nm = Object.fromEntries(ret.networks.map((n) => [n.id, n.name]));
  return Object.entries(ret.latest_level).map(([id, [gm, n, md]]) => {
    const name = nm[id], notes = [];
    if (n < 1000) notes.push("puține produse comune");
    if (COPIED.includes(name)) notes.push("prețuri parțial copiate");
    const frozen = (META.frozen || []).includes(name);
    if (frozen) notes.push("prețuri neschimbate din " + monLong(date(META.frozen_since + "-01")));
    return { name, v: md, v2: gm, n, frozen, color: netColor(name),
      tip: [name, "mediana raporturilor: " + fmt.d(md), "media geometrică: " + fmt.d(gm), "n = " + fmt.n(n), ...notes] };
  }).sort((a, b) => a.frozen - b.frozen || a.v - b.v);   // a frozen network goes below the ranked ones
}
export const levelDomain = (rows) => [Math.min(88, Math.floor(Math.min(...rows.map((r) => Math.min(r.v, r.v2))) - 1)), Math.max(108, Math.ceil(Math.max(...rows.map((r) => Math.max(r.v, r.v2))) + 1))];
// frozen network (META.frozen, a stale list in the source): never the subject of a "cheapest / dearest / lowest / highest" sentence,
// never a bold minimum, never in a ranking position. live() drops it from a sentence; liveFirst() keeps it, below the ranked rows.
export const isFrozen = (n) => (META.frozen || []).includes(n);
export const live = (a, name = (x) => x.name) => a.filter((x) => !isFrozen(name(x)));
export const liveFirst = (a, name = (x) => x.name) => [...live(a, name), ...a.filter((x) => isFrozen(name(x)))];
// cheapest and dearest network
export const levelEnds = (rows) => { const l = live(rows); return { lo: l[0], hi: l.at(-1) }; };
// average months between price changes, all networks (changes per product-store per 30 days)
export const changeMonths = (v) => { const t = v.per_network.reduce((a, x) => [a[0] + x.n_changes, a[1] + x.pair_days], [0, 0]); return t[1] / t[0] / 30; };
export const changeEvery = (v) => Math.max(1, Math.round(changeMonths(v)));   // headline of variabilitate.html, in whole months
// headline helpers of the detail pages; the overview (index.html) uses the same ones, so the pages cannot disagree
export const promoTotal = (P) => Object.values(P.networks).reduce((a, x) => a + x[0], 0);   // promotii.json: real promotions, all networks
export const storeSpread = (m) => liveFirst([...m.classification].sort((a, b) => b.share_gt_10 - a.share_gt_10));   // magazine.json: largest share of products > 10 % apart first
export const ownLabel = (M) => liveFirst(Object.entries(M.pl_share).map(([n, [a, b]]) => ({ n, a, b, v: a / b })).sort((x, y) => y.v - x.v), (x) => x.n);   // marci.json: own-label share per network
export const availShares = (D) => { const C = D.classes.total, t = Object.values(C).reduce((a, b) => a + b, 0); return { one: (C["o singură rețea"] || 0) / t, every: (C["peste tot"] || 0) / t }; };   // disponibilitate.json
// food total of cost.json: official food change (Eurostat HICP CP01) between the same months as ours; both numbers, no verdict.
// Eurostat lags one month, so "official.to" is one month before the last week of the index.
// cost: when given, one more sentence says where the gap comes from (fruit and vegetables), only if both groups fell more at Eurostat than in our data. short: no numbers (overview card).
export const foodCompare = (I, cost, short) => { const o = I.q.official; if (!o) return "";
  const fv = cost ? ["g_fructe", "g_legume"].map((id) => cost.series.find((q) => q.id === id)).filter((q) => q?.official && q.ours_same != null && q.official.change < q.ours_same) : [];
  const why = fv.length < 2 || !(o.change < I.q.ours_same) ? "" : short ? " Diferența vine mai ales din fructe și legume."
    : ` Diferența vine mai ales din ${fv.map((q) => `${q.name.toLowerCase()} (Eurostat ${fmt.sg(q.official.change)}, la noi ${fmt.sg(q.ours_same)})`).join(" și ")}.`;
  const m = (z) => mon(date(z + "-01"));
  return `Alimente, Eurostat (IAPC), ${m(o.from)}–${m(o.to)}: ${fmt.sg(o.change)}. Produse din supermarket, ${m(o.from)}–${m(o.to)}: ${fmt.sg(I.q.ours_same)}; ${m(o.from)}–${mon(date(I.last))}: ${fmt.sg(I.change)}.${why}`; };
// cost.json baskets: ranked networks, cheapest first; a frozen network is never the cheapest or the dearest. Same sentence on cost.html and on the overview.
export function basketEnds(b) {
  const r = live(b.per_network_latest, (z) => z.network).filter((z) => z.cost_week != null).sort((p, q) => p.cost_week - q.cost_week);
  return { lo: r[0], hi: r.at(-1), text: (name) => `${name ? name + ": c" : "C"}el mai ieftin la ${r[0].network} (${fmt.d(r[0].cost_week, 1)} lei pe săptămână), cel mai scump la ${r.at(-1).network} (${fmt.d(r.at(-1).cost_week, 1)} lei).` };
}
export const TOWN = { "<5k": "localități sub 5.000 de locuitori", "5–20k": "localități de 5.000–20.000 de locuitori", "20–100k": "orașe de 20.000–100.000 de locuitori", "100–300k": "orașe de 100.000–300.000 de locuitori", ">300k": "București" };
// geografie.json: strongest town-size effect among networks without copied prices (bucket with >= 30 stores)
export function townTop(G) {
  let t = null;
  for (const n of NETS.filter((q) => G.networks.includes(q) && !COPIED.includes(q) && !isFrozen(q))) for (const b of G.buckets) { const c = G.c1[n][b]; if (c?.n >= 30 && (!t || Math.abs(c.med - 100) > Math.abs(t.v - 100))) t = { n, b, v: c.med, k: c.n }; }
  return t;
}

// ---------- level 3: pack size and unit price ----------
// pack text from [qty in kg|l|buc, base, n_pack]: 0.25 kg -> "250 g"; 1.98 l x6 -> "6 × 0,33 l"
export function packText(qty, base, n = 1) {
  const one = qty / (n || 1);
  const t = (q) => base === "kg" ? (q < 1 ? fmt.d(q * 1000, 0) + NB + "g" : fmt.d(q, q % 1 ? 2 : 0) + NB + "kg") : base === "l" ? (q < 1 ? fmt.d(q * 1000, 0) + NB + "ml" : fmt.d(q, q % 1 ? 2 : 0) + NB + "l") : fmt.d(q, 0) + NB + "buc";
  return n > 1 ? `${n} × ${t(one)}` : t(qty);
}
export const unitPrice = (price, qty, base) => (price == null || !qty ? null : price / qty);
export const fmtUP = (price, qty, base, d = 2) => (price == null || !qty ? "–" : fmt.d(price / qty, d) + NB + "lei/" + base);

// ---------- level 3: "Datele acestei pagini" box (one component, text per page) ----------
const TA = "Prețurile din Penny, Lidl, Kaufland și Supeco sunt parțial copiate între magazine.";
const BOX = {
  "index.html": ["Concluziile celorlalte pagini, indicele prețurilor obișnuite și nivelul fiecărei rețele.", "Fiecare card folosește calculul paginii la care duce. Indicele: același produs în aceeași rețea, săptămână cu săptămână; fără promoții. Nivelul rețelei: 100 = mediana rețelelor, pe produse comune.", [TA]],
  "cost.html": ["Evoluția prețurilor obișnuite, coșurile și inflația oficială.", "Indice înlănțuit al mediei geometrice a modificărilor de preț, pe produse prezente în ambele săptămâni, fără promoții; baza 100 în prima săptămână comparabilă. Coșurile iau cel mai mic preț de rețea.", [TA, "Inflația oficială se compară doar ca ritm lunar."]],
  "retele.html": ["Nivelul de preț al fiecărei rețele față de mediană.", "Raportul dintre prețul unei rețele și mediana rețelelor, pe produse comune, în ultimele săptămâni. 100 = mediana; prețuri obișnuite, fără promoții.", [TA, "Compară doar produsele din cel puțin două rețele."]],
  "magazine.html": ["Diferențele de preț dintre magazinele aceleiași rețele.", "Prețul magazinului față de mediana rețelei, pe aceleași produse, în ultimele 30 de zile; 100 = mediana rețelei. Fiecare magazin are cel puțin 30 de produse.", [TA, "Mega nu marchează promoțiile."]],
  "variabilitate.html": ["Cât de des și cât de mult se schimbă prețurile.", "Schimbări de preț la același produs și magazin, la 30 de zile. Prețurile sunt cele obișnuite, fără trecerile în și din promoție; promoția este un indicator al rețelei, nu avem prețul vechi.", [TA, "Mega nu marchează promoțiile.", "Promoțiile vechi de peste 60 de zile nu se numără."]],
  "produse.html": ["Căutare de produse și cele mai mari diferențe între rețele.", "Produse cu același cod în cel puțin două rețele; prețul obișnuit (fără promoții) este mediana magazinelor rețelei, pe săptămână.", [TA, "Un cod poate avea ambalaje diferite; prețul pe kg apare doar când găsim mărimea în nume."]],
  "produs.html": ["Prețul unui produs în fiecare rețea, pe săptămână, și verdictul «Merită acum?».", "Prețul obișnuit (fără promoții) este mediana magazinelor rețelei, în ultima săptămână cu date; verdictul compară prețul actual cu istoricul rețelei.", [TA, "Mega nu marchează promoțiile.", "Un cod poate avea ambalaje diferite; vezi avertismentul."]],
  "geografie.html": ["Prețuri pe județe și după mărimea localității.", "Indicele magazinului față de mediana rețelei, pe aceleași produse; 100 = mediana rețelei. Grupat pe județ și treaptă de populație. Magazinele au cel puțin 50 de produse comparate, în ultimele 30 de zile.", [TA, "Pentru Penny, Lidl, Kaufland și Supeco folosim doar prețurile citite direct, nu pe cele copiate.", "Unele județe au puține magazine."]],
  "localitate.html": ["Rețelele, magazinele și coșurile dintr-o localitate (UAT).", "Nivelul rețelei este cel din toată țara (100 = mediana rețelelor). Indicele magazinului: prețul lui față de mediana rețelei, pe aceleași produse; 100 = mediana rețelei. Coșul: prețul obișnuit din ultima zi, mediana magazinelor rețelei din localitate, pe produsele comune rețelelor comparate.", [TA + " Coșul lor din localitate este aproape de cel din țară.", "Pentru Penny, Lidl, Kaufland și Supeco folosim doar prețurile citite direct sau confirmate de o citire.", "Coșurile au doar produse de cămară, fără produse proaspete.", "Un singur magazin este o singură observație, nu o medie.", "Localitatea este unitatea administrativă (UAT): București este o singură localitate."]],
  "locatii.html": ["Unde sunt magazinele celor 9 rețele și tiparele locațiilor lor.", "Fiecare magazin activ, cu coordonatele și localitatea (UAT) din sursă; populația localității din recensământul 2021 (INS). O rețea este prezentă într-o localitate dacă are cel puțin un magazin acolo.", ["Doar cele 9 rețele din sursă; magazinele mici și lanțurile regionale lipsesc.", "Satele mici: număr minim. Căutarea magazinelor a pornit din localitățile de cel puțin 2.500 de locuitori.", "Sursa nu are date de deschidere: pagina nu spune cine a venit primul.", "București este o singură localitate.", "Cora: lista sursei este veche (magazinele au devenit Carrefour în 2024); pe hartă este un inel gri și nu intră în comparații."]],
  "disponibilitate.html": ["Câte produse are fiecare rețea și cât de răspândite sunt.", "«Activ» înseamnă un preț valabil în ultimele patru zile; sursa nu arată retragerea unui produs. «Peste tot» = în cel puțin 5 rețele și în cel puțin jumătate din magazinele rețelelor fără prețuri copiate.", [TA, "Lățimea nu se măsoară pentru rețelele cu prețuri copiate."]],
  "promotii.html": ["Promoții reale: prețuri cu cel puțin 10 % sub prețul obișnuit al rețelei.", "Prețul actual față de mediana prețurilor obișnuite din ultimele 30 de zile, în aceeași rețea. Scoatem produsele cu ambalaje diferite sub același cod și pe cele cu istoric scurt.", ["Mega nu marchează promoțiile; arătăm doar scăderile de preț.", TA, "Scăderile de peste 60 % sunt separate, pentru verificare.", "Arătăm cel mult 1.200 de promoții pe rețea, cele mai mari în lei."]],
  "explorator.html": ["Produsele după categorie, marcă, ambalaj și preț pe unitate.", "Filtre în pagină; prețul pe kg, litru sau bucată apare când găsim mărimea ambalajului în nume. Ordonare după preț pe unitate, diferența dintre rețele sau răspândire.", ["Marca lipsește la Auchan și Penny.", "Prețul pe unitate apare doar cu încredere mare sau medie.", "Un cod poate avea ambalaje diferite."]],
  "populare.html": ["Produse și categorii cu cea mai mare răspândire și comparația pe prețul pe unitate.", "Popularitate = numărul de rețele și de magazine care vând produsul; nu avem date de vânzări.", ["Compară categorii, nu același produs: gama diferă de la o rețea la alta.", TA]],
  "marci.html": ["Nivelul de preț al mărcilor și al mărcilor proprii, pe rețea.", "Mărcile se compară prin același produs în mai multe rețele: prețul rețelei față de mediana rețelelor. Marca proprie față de mărci: mediana prețului pe kg sau litru în aceeași categorie.", ["Auchan și Penny nu trimit marca: pentru ele găsim marca proprie doar după numele produsului, deci ponderea lor este subestimată.", "Marca proprie față de mărci compară game diferite, nu același produs.", TA]],
  "metodologie.html": ["Metodele și calitatea datelor.", "Vezi secțiunile de mai sus.", [TA]],
};
// one sentence for every page that shows a frozen network
const frozenBox = () => (isFrozen("Cora") ? [`Cora: prețuri neschimbate în sursă din ${monLong(date(META.frozen_since + "-01"))} ${META.frozen_since.slice(0, 4)} (rețea preluată de Carrefour); nu intră în clasamente.`] : []);
const CATP = ["cost.html", "retele.html", "explorator.html", "populare.html", "marci.html", "produs.html"];   // pages that show categories
const LOWN = ["populare.html", "marci.html", "retele.html"];   // pages that compare networks on few products
export const LOW_N = 10;   // a network cell with fewer products than this is grey, with "date puține"
export function dataBox(extra = {}) {
  const f = location.pathname.split("/").pop() || "index.html", b = BOX[f] || ["", "", []], x = { ...extra };
  b[2] = [...b[2], "Doar alimente și băuturi din supermarketuri.", ...(f === "metodologie.html" ? [] : frozenBox()),
    ...(CATP.includes(f) && META.n_categ_fixed ? [`Categoria este corectată pentru ${fmt.n(META.n_categ_fixed)} de produse (vin, bere, ciocolată, cafea, gumă), după reguli pe nume; categoria sursei rămâne în date.`] : []),
    ...(["index.html", "cost.html"].includes(f) && META.gaps?.length ? [`${META.gaps.map((g) => `Între ${dmy(g.from)} și ${dmy(g.to)}`).join(", ")} colectarea a acoperit puține magazine: zona hașurată, fără date.`, "Peste gol comparăm direct prețurile din aceleași magazine, la capetele golului.", ...(META.frozen?.length ? [`${META.frozen.join(", ")} nu intră în indice: prețurile ei nu s-au schimbat din ${monLong(date(META.frozen_since + "-01"))}.`] : []), "Pe grupe, Eurostat arată variații mai mari decât ale noastre în aceeași perioadă; nu știm încă de ce."] : []),
    ...(LOWN.includes(f) ? [`O celulă cu mai puțin de ${LOW_N} produse este gri și are mențiunea «date puține»; nu intră în titluri și în «cel mai ieftin».`] : [])].filter((t, i, a) => a.indexOf(t) === i);
  const rows = [["Rezultat", x.rez || b[0]], ["Data", META.last_day ? "ultima observație: " + dmy(META.last_day) : "–"],
    ["Acoperire", x.acop || (META.n_stores ? `${fmt.n(META.n_stores)} magazine, ${META.n_networks} rețele, ${fmt.n(META.n_products)} produse (${fmt.n(META.n_panel)} în cel puțin două rețele)` : "–")],
    ["Cum comparăm", x.cum || b[1]], ["Limite", [...(x.limite || []), ...b[2]]]];
  return h("section", { class: "databox" }, [h("h2", { text: "Datele acestei pagini" }), h("dl", {}, rows.flatMap(([k, v]) => [h("dt", { text: k }),
    h("dd", {}, Array.isArray(v) ? h("ul", {}, v.map((t) => h("li", { text: t }))) : v)]))]);
}

// ---------- Pinz (page notes and highlights; owner, 2026-12-08) ----------
// Loaded from jsDelivr at the major alias @1 (owner, 2026-12-09): each 1.x release arrives with no site change.
// A new major needs a change of PINZ_VERSION here. Never @latest.
// data-site and data-root are part of each stored note's id: a change orphans the notes of every visitor.
// routeKey keeps only "id" and "uat" from the hash (produs.html#id=N is one page per product, localitate.html#uat=N one page per locality); other hash keys (r=, the network filter) are view state.
const PINZ_VERSION = "1";
window.PinzConfig = { routeKey: (u) => { const m = /[#&](id|uat)=(\d+)/.exec(u.hash); return m ? m[1] + "=" + m[2] : ""; } };
{
  const pz = Object.assign(document.createElement("script"), { src: `https://cdn.jsdelivr.net/gh/pax/pinz@${PINZ_VERSION}/dist/pinz.js`, defer: true });
  Object.assign(pz.dataset, { site: "preturi", root: "main", email: "cancelarie@gov2.ro" });
  document.body.append(pz);
}
