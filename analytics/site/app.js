import * as Plot from "https://cdn.jsdelivr.net/npm/@observablehq/plot@0.6.16/+esm";
export { Plot };
const nf = (d) => new Intl.NumberFormat("ro-RO", { maximumFractionDigits: d, minimumFractionDigits: d });
export const fmt = {
  n: (x) => (x == null ? "–" : nf(0).format(x)),
  d: (x, d = 1) => (x == null ? "–" : nf(d).format(x)),
  p: (x, d = 1) => (x == null ? "–" : nf(d).format(x * 100) + "%"),
  s: (x, d = 1) => (x == null ? "–" : (x > 0 ? "+" : "") + nf(d).format(x) + "%"),
};
export const date = (s) => new Date(s + "T00:00:00Z");
export const COLORS = { Auchan: "#1b9e77", Carrefour: "#3a6fd8", Cora: "#8c564b", Kaufland: "#d62728", Lidl: "#e6b800", Mega: "#9467bd", Penny: "#e377c2", Profi: "#ff7f0e", Selgros: "#7f7f7f", Supeco: "#17becf" };
export const netColor = (n) => COLORS[n] || "#888";
export async function get(name) {
  const r = await fetch("data/" + name + ".json");
  if (!r.ok) throw new Error(name + ": " + r.status);
  return r.json();
}
const PAGES = [["index.html", "Acasă"], ["cost.html", "Cost"], ["retele.html", "Rețele"], ["magazine.html", "Magazine"], ["variabilitate.html", "Variabilitate"], ["metodologie.html", "Metodologie"]];
export function nav() {
  const here = location.pathname.split("/").pop() || "index.html";
  document.querySelector("header.top").innerHTML =
    '<div class="in"><div class="brand">Prețuri · analiză locală</div><nav>' +
    PAGES.map(([h, t]) => `<a href="${h}"${h === here ? ' class="on" aria-current="page"' : ""}>${t}</a>`).join("") +
    "</nav></div>";
}
export function put(id, node) { document.getElementById(id).replaceChildren(node); }
export function cap(id, text) { document.getElementById(id).textContent = text; }
export function table(rows, cols) {
  const t = document.createElement("table");
  t.innerHTML = "<thead><tr>" + cols.map((c) => `<th>${c[0]}</th>`).join("") + "</tr></thead><tbody>" +
    rows.map((r) => "<tr>" + cols.map((c) => `<td>${c[1](r)}</td>`).join("") + "</tr>").join("") + "</tbody>";
  const w = document.createElement("div"); w.className = "tw"; w.appendChild(t); return w;
}
export function fail(e) {
  console.error(e);
  const m = document.querySelector("main"); const p = document.createElement("p");
  p.className = "err"; p.textContent = "Datele nu s-au încărcat: " + e.message; m.prepend(p);
}
export const W = () => Math.min(1008, document.documentElement.clientWidth - 32);
