"use strict";
/* The data explorer. Each cube row is:
   quarter, history, size tenth, popularity tenth, rows, sum sold, exits, any sale,
   test rows, test sum sold, test sum GLM, test sum LGBM */
const HISTORY = ["New", "Kept", "Partly sold"];
const Q = D.quarters.map(quarterName);
const everything = () => ({ from: 0, to: Q.length - 1, history: -1, size: -1, popular: -1 });
const filter = everything();

function options(id, items) {
  const el = $(id), key = id.slice(3);
  el.innerHTML = items.map(([v, t]) => `<option value="${v}">${t}</option>`).join("");
  el.value = filter[key];
  el.onchange = () => { filter[key] = Number(el.value); render(); };
}
const tenths = [[-1, "All"], ...Array.from({ length: 10 }, (_, i) => [i, `Tenth ${i + 1}${i === 0 ? " (smallest)" : i === 9 ? " (largest)" : ""}`])];
function setup() {
  options("#f-from", Q.map((q, i) => [i, q]));
  options("#f-to", Q.map((q, i) => [i, q]));
  options("#f-history", [[-1, "All"], ...HISTORY.map((h, i) => [i, h])]);
  options("#f-size", tenths);
  options("#f-popular", tenths);
}

/* skip names the filters a chart ignores because it shows all their values */
const keeps = (r, skip = "") =>
  r[0] >= filter.from && r[0] <= filter.to &&
  (skip.includes("history") || filter.history < 0 || r[1] === filter.history) &&
  (skip.includes("size") || filter.size < 0 || r[2] === filter.size) &&
  (skip.includes("popular") || filter.popular < 0 || r[3] === filter.popular);
const add = (a, r) => { for (let i = 0; i < 8; i++) a[i] += r[i + 4]; return a; };
const zero = () => Array(8).fill(0);
const over = (a, b) => (b ? a / b : null);

function grouped(count, key, skip) {
  const sums = Array.from({ length: count }, zero);
  for (const r of D.cube) if (keeps(r, skip)) add(sums[r[key]], r);
  return sums;
}
function quarterly() {
  return grouped(Q.length, 0).slice(filter.from, filter.to + 1).map((s, i) => ({
    quarter: Q[filter.from + i], rows: s[0], sold: over(s[1], s[0]), exits: over(s[2], s[0]), any: over(s[3], s[0]),
    test: over(s[5], s[4]), glm: over(s[6], s[4]), lgbm: over(s[7], s[4]),
  }));
}
const forecastSeries = (sums) => [
  { name: "Test actual", colour: C.muted, values: sums.map((s) => over(s[5], s[4]) || 0) },
  { name: "GLM", colour: C.blue, values: sums.map((s) => over(s[6], s[4]) || 0) },
  { name: "LightGBM", colour: C.orange, values: sums.map((s) => over(s[7], s[4]) || 0) },
];

function render() {
  const [n, sold, exits, any, tn, ty, tg, tl] = D.cube.reduce((a, r) => (keeps(r) ? add(a, r) : a), zero());
  const value = (v) => (v === null ? "none" : pct(v));
  $("#tiles").innerHTML = [
    [short(n), "positions"], [value(over(sold, n)), "average fraction sold"], [value(over(exits, n)), "closed completely"],
    [value(over(ty, tn)), "actual, test managers"], [value(over(tg, tn)), "GLM forecast, test"], [value(over(tl, tn)), "LightGBM forecast, test"],
  ].map(([a, b]) => `<div><b>${a}</b><span>${b}</span></div>`).join("");

  const rows = quarterly();
  lineChart($("#d-time"), rows.map((r) => r.quarter), [
    { name: "Actual, all rows", colour: C.white, values: rows.map((r) => r.sold) },
    { name: "Test actual", colour: C.muted, values: rows.map((r) => r.test), dash: true },
    { name: "GLM", colour: C.blue, values: rows.map((r) => r.glm) },
    { name: "LightGBM", colour: C.orange, values: rows.map((r) => r.lgbm) },
  ], { height: 290, ticks: 9 });

  barChart($("#d-outcome"), ["Kept", "Part sold", "Closed"], [{ name: "share of positions", colour: C.muted, values: [n - any, any - exits, exits].map((v) => over(v, n) || 0) }], { height: 290 });
  barChart($("#d-history"), HISTORY, forecastSeries(grouped(3, 1, "history")), { height: 260 });
  lineChart($("#d-sizes"), tenths.slice(1).map((t) => String(t[0] + 1)), forecastSeries(grouped(10, 2, "size")), { height: 260, ticks: 10, min: 0 });
  heat();
}

function heat() {
  const cells = Array.from({ length: 100 }, () => [0, 0]);
  for (const r of D.cube) if (keeps(r, "size popular")) { const c = cells[r[2] * 10 + r[3]]; c[0] += r[4]; c[1] += r[5]; }
  const values = cells.map((c) => over(c[1], c[0]));
  const seen = values.filter((v) => v !== null), lo = Math.min(...seen), hi = Math.max(...seen);
  const size = 36, left = 30, chosen = filter.size >= 0 || filter.popular >= 0;
  const rects = values.map((v, i) => {
    const s = Math.floor(i / 10), p = i % 10, strength = v === null ? 0 : 0.08 + 0.92 * ((v - lo) / (hi - lo || 1));
    const on = chosen && (filter.size < 0 || filter.size === s) && (filter.popular < 0 || filter.popular === p);
    const tip = `Size tenth ${s + 1}, popularity tenth ${p + 1}\n${v === null ? "no rows" : `sold ${pct(v)} on average\n${fmt(cells[i][0])} positions`}`;
    return `<rect class="hit" data-s="${s}" data-p="${p}" x="${left + p * size}" y="${(9 - s) * size}" width="${size - 1}" height="${size - 1}" fill="${C.blue}" fill-opacity="${strength}" stroke="${on ? C.text : "none"}" data-tip="${tip}"/>`;
  }).join("");
  $("#d-heat").innerHTML = `<svg viewBox="0 0 ${left + 360} 382" style="max-width:420px">${rects}<text x="${left + 180}" y="377" text-anchor="middle">stock popularity, low to high</text><text transform="translate(16 180) rotate(-90)" text-anchor="middle">position size, low to high</text></svg>` +
    (seen.length ? `<p class="source">Brighter means more selling: ${pct(lo)} to ${pct(hi)}.</p>` : "");
}
$("#d-heat").addEventListener("click", (e) => {
  if (!e.target.dataset.s) return;
  const s = Number(e.target.dataset.s), p = Number(e.target.dataset.p);
  const same = filter.size === s && filter.popular === p;
  filter.size = same ? -1 : s;
  filter.popular = same ? -1 : p;
  setup(); render();
});

$("#f-reset").onclick = () => { Object.assign(filter, everything()); setup(); render(); };
$("#d-csv").onclick = () => {
  const header = ["quarter", "rows", "sold", "exits", "any", "test", "glm", "lgbm"];
  const text = [header.join(","), ...quarterly().map((r) => header.map((k) => r[k] ?? "").join(","))].join("\n");
  const link = document.createElement("a");
  link.href = URL.createObjectURL(new Blob([text], { type: "text/csv" }));
  link.download = "selling_by_quarter.csv";
  link.click();
  URL.revokeObjectURL(link.href);
};

/* Stock table. Each stock's rows: quarter, holders, average sold, share closed */
const stocks = D.stocks.map((s, i) => {
  const weight = s.q.reduce((a, r) => a + r[1], 0);
  return {
    i,
    name: s.name,
    holders: s.q.at(-1)[1],
    sold: s.q.reduce((a, r) => a + r[1] * r[2], 0) / weight,
    exits: s.q.reduce((a, r) => a + r[1] * r[3], 0) / weight,
    trend: s.q.map((r) => r[2]),
  };
});
const COLUMNS = [["name", "Issuer", (v) => esc(v)], ["holders", "Holders, latest", fmt], ["sold", "Avg sold", (v) => pct(v)], ["exits", "Closed", (v) => pct(v)]];
let sortBy = "holders", down = true, chosenStock = stocks.find((s) => s.name.toUpperCase().startsWith("APPLE")) || stocks[0];

function sparkline(values) {
  const most = Math.max(...values, 1e-9), x = scale(0, values.length - 1, 0, 110), y = scale(0, most, 17, 1);
  return `<svg viewBox="0 0 110 18"><path d="M${values.map((v, i) => `${x(i).toFixed(1)},${y(v).toFixed(1)}`).join("L")}" fill="none" stroke="${C.muted}"/></svg>`;
}
function table() {
  const wanted = $("#s-search").value.toUpperCase();
  const rows = stocks.filter((s) => s.name.toUpperCase().includes(wanted))
    .sort((a, b) => (a[sortBy] > b[sortBy] ? 1 : -1) * (down ? -1 : 1));
  $("#stocks").innerHTML = `<thead><tr>${COLUMNS.map(([key, label]) => `<th class="${key === "name" ? "" : "n"}" data-key="${key}">${label}${key === sortBy ? (down ? " ↓" : " ↑") : ""}</th>`).join("")}<th>Avg sold by quarter</th></tr></thead><tbody>` +
    rows.map((s) => `<tr data-i="${s.i}">${COLUMNS.map(([key, , show]) => `<td class="${key === "name" ? "" : "n"}">${show(s[key])}</td>`).join("")}<td>${sparkline(s.trend)}</td></tr>`).join("") + "</tbody>";
}
function stock() {
  const at = new Map(D.stocks[chosenStock.i].q.map((r) => [r[0], r]));
  const series = (k) => Q.map((_, q) => (at.has(q) ? at.get(q)[k] : null));
  $("#s-title").textContent = `${chosenStock.name}: selling and number of holders by quarter`;
  lineChart($("#s-sold"), Q, [{ name: "Average sold", colour: C.white, values: series(2) }, { name: "Closed", colour: C.orange, values: series(3) }], { height: 220, ticks: 5, min: 0 });
  lineChart($("#s-holders"), Q, [{ name: "Holders", colour: C.blue, values: series(1) }], { height: 170, ticks: 5, min: 0, format: (v) => fmt(v) });
}
$("#stocks").addEventListener("click", (e) => {
  const head = e.target.closest("th[data-key]"), row = e.target.closest("tr[data-i]");
  if (head) { down = head.dataset.key === sortBy ? !down : head.dataset.key !== "name"; sortBy = head.dataset.key; table(); }
  if (row) { chosenStock = stocks[Number(row.dataset.i)]; stock(); }
});
$("#s-search").oninput = table;

setup();
render();
table();
stock();
addEventListener("resize", () => { render(); stock(); });
