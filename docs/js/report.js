"use strict";
/* The figures of the written part, from top to bottom. */
const O = D.overview;
const MET = D.metrics;
const two = (v) => v.toFixed(2);
const rank = (model) => Object.entries(D.importance[model]).sort((a, b) => b[1] - a[1]);
const listed = (names) => names.length < 2 ? names.join("") : `${names.slice(0, -1).join(", ")} and ${names.at(-1)}`;
const lastQ = quarterName(D.quarters.at(-1)), firstQ = quarterName(D.quarters[0]);

/* Small bar chart without axes */
function spark(values, colour = C.muted, height = 46) {
  const most = Math.max(...values, 1e-12), w = 200 / values.length;
  const bars = values.map((v, i) => `<rect x="${i * w}" y="${height - (v / most) * height}" width="${Math.max(0.5, w - 1)}" height="${(v / most) * height}" fill="${colour}"/>`).join("");
  return `<svg viewBox="0 0 200 ${height}" preserveAspectRatio="none" style="height:${height}px">${bars}</svg>`;
}

/* Variables ordered by the gap between their highest and lowest group */
const spread = Object.entries(D.deciles).map(([name, d]) => {
  const seen = d.sold.filter((_, i) => d.rows[i]);
  return [name, Math.max(...seen) - Math.min(...seen)];
}).sort((a, b) => b[1] - a[1]);
const [widest] = spread[0];
const widestSold = D.deciles[widest].sold.filter((_, i) => D.deciles[widest].rows[i]);

/* ---------- opening ---------- */
$("#preview").hidden = !D.preview;
$("#meta").textContent = `SEC Form 13F · FRED · positions dated ${firstQ} to ${lastQ} · ${fmt(O.rows)} positions · ${fmt(O.managers)} managers`;
const mseGain = 1 - MET.lgbm.mse / MET.baseline.mse;
$("#abstract").textContent = `When many managers sell the same stock at the same time, its price can fall sharply and its other holders are exposed. This study uses SEC Form 13F filings to forecast, for each position a manager holds at quarter end, the fraction of its shares sold by the end of the next quarter. LightGBM cuts mean squared error by ${pct(mseGain, 0)} against predicting the training average and ranks positions with a Gini of ${two(MET.lgbm.gini)} on managers it never saw, but it is weak at telling whether any selling happens (AUC ${two(MET.lgbm.any_auc)}).`;
$("#findings").innerHTML = [
  `<b>${pct(O.kept, 0)}</b> of positions are not reduced and <b>${pct(O.sold, 0)}</b> are closed completely. The average fraction sold is <b>${pct(O.mean)}</b>.`,
  `LightGBM cuts mean squared error by <b>${pct(mseGain)}</b> against predicting the training average. GLM: <b>${pct(1 - MET.glm.mse / MET.baseline.mse)}</b>.`,
  `Ranking is the stronger result: Gini <b>${two(MET.lgbm.gini)}</b>, exit AUC <b>${two(MET.lgbm.exit_auc)}</b>. Any-sale AUC is only <b>${two(MET.lgbm.any_auc)}</b>.`,
  `LightGBM relies most on ${listed(rank("lgbm").slice(0, 3).map((r) => `<b>${plainName(r[0])}</b>`))}.`,
].map((t) => `<li>${t}</li>`).join("");

$("#cards").innerHTML = [
  ["#target", "Target", pct(O.sold, 0), "of positions closed completely within a quarter", spark(D.histogram.map((h) => h[1]))],
  ["#features", "Widest gap", `${pct(Math.min(...widestSold), 0)} to ${pct(Math.max(...widestSold), 0)}`, `average sold across tenths of ${plainName(widest)}`, spark(D.deciles[widest].sold, C.orange)],
  ["#results", "Accuracy", two(MET.lgbm.gini), "LightGBM Gini on unseen managers", spark([MET.baseline.gini, MET.glm.gini, MET.lgbm.gini], C.blue)],
  ["#dashboard", "Over time", pct(O.mean), "average fraction sold, all quarters", `<div id="card-time"></div>`],
].map(([link, label, number, text, chart]) => `<a href="${link}"><h3>${label}</h3><strong>${number}</strong><span>${text}</span>${chart}</a>`).join("");
const perQuarter = D.quarters.map(() => [0, 0]);
for (const r of D.cube) { perQuarter[r[0]][0] += r[4]; perQuarter[r[0]][1] += r[5]; }
$("#card-time").innerHTML = spark(perQuarter.map((q) => q[1] / q[0]));

/* ---------- 01 the filing: notes mark columns ---------- */
const notes = [...document.querySelectorAll(".notes li")];
function mark(name) {
  notes.forEach((n) => n.classList.toggle("on", n.dataset.for === name));
  document.querySelectorAll("[data-mark]").forEach((m) => m.classList.toggle("on", m.dataset.mark === name));
}
notes.forEach((n) => { n.onpointerenter = n.onfocus = n.onclick = () => mark(n.dataset.for); });
mark("value");

/* ---------- 02 cleaning funnel ---------- */
const FILINGS = 409685, LINES = 116174631;
const funnel = [
  { short: "All filings", unit: "filings", left: 409685, text: "Every 13F filing in the 54 files. One dot is about 186 filings." },
  { short: "Notices", unit: "filings", left: 322966, out: "notices", text: "86,719 are notices: another manager reports those holdings, so they are removed. <code>clean_filings</code>" },
  { short: "Start date", unit: "filings", left: 321752, out: "before June 2013", text: "1,214 report a quarter before 30 June 2013 and are removed. <code>clean_filings</code>" },
  { short: "Amendments", unit: "filings", left: 311388, out: "replaced", text: "10,364 are replaced by a later restatement. \"New holdings\" amendments stay. <code>apply_amendments</code>" },
  { short: "Lines", unit: "holding lines", left: 116174631, text: "The kept filings contain 116.2 million lines. From here one dot is about 53,000 lines." },
  { short: "Shares only", unit: "holding lines", left: 108305001, out: "options, bonds, zero", text: "7,869,630 option, bond and zero-share lines are removed. <code>clean_holdings</code>" },
  { short: "Add up", unit: "positions", left: 76595920, out: "merged lines", text: "Lines for one manager, stock and quarter are added. 76.6 million positions remain. <code>sum_duplicates</code>" },
  { short: "Outcome", unit: "rows to model", left: 71974369, out: "no outcome", text: "A row needs an outcome (the manager files again and someone still holds the stock) and an earlier quarter for history. 4,621,551 are removed, including the first and last quarters. <code>make_target</code>" },
];
funnel.forEach((s) => { s.number = fmt(s.left); });

makeScene("#funnel", funnel, (k, box) => {
  const lines = k >= 4, start = lines ? 4 : 0, total = lines ? LINES : FILINGS;
  const narrow = box.w < 600;
  const main = { x: box.x, y: box.y + 20, w: box.w * (narrow ? 0.54 : 0.68), h: box.h - 30 };
  const side = { x: box.x + box.w * (narrow ? 0.58 : 0.72), w: box.w * (narrow ? 0.42 : 0.28) };
  const sizes = [funnel[k].left];
  for (let j = start + 1; j <= k; j++) sizes.push(funnel[j - 1].left - funnel[j].left);
  const counts = share(sizes, COUNT);
  const colour = lines ? C.white : C.blue;
  const places = fill(counts[0], main, colour, 0.8, 5);
  const labels = [{ x: main.x, y: main.y - 8, text: `kept: ${fmt(funnel[k].left)}`, colour: C.text, align: "left" }];
  const slot = (box.h - 10) / 3;
  for (let j = 1; j < sizes.length; j++) {
    const top = box.y + 20 + (j - 1) * slot;
    places.push(...fill(counts[j], { x: side.x, y: top + 18, w: side.w, h: slot - 42 }, C.orange, 0.6, 30 + j));
    labels.push({ x: side.x, y: top - 4, text: funnel[start + j].out, colour: C.orange, align: "left" });
    labels.push({ x: side.x, y: top + 9, text: `removed: ${short(sizes[j])}`, colour: C.muted, align: "left" });
  }
  return { places, labels };
});

/* ---------- 03 splits, then the target ---------- */
function appleBins(factor) {
  const bins = Array(40).fill(0);
  D.apple.counts.forEach((n, i) => { bins[Math.min(39, Math.floor(((i + 0.5) / 20 / factor) * 5))] += n; });
  return bins;
}
const targetBins = Array(22).fill(0);
D.histogram.forEach(([b, n]) => { targetBins[b] = n; });
const splitSteps = [
  { short: "All positions", unit: "positions not reduced", number: pct(targetBins[0] / O.rows), text: `The target for all ${fmt(O.rows)} positions, with share counts adjusted for splits (last two steps). The left column is 0: no selling, including purchases. The columns between are steps of 5%.` },
  { short: "Full exits", unit: "positions closed completely", number: pct(targetBins[21] / O.rows), text: "The right column is 1: the position is gone. Because values pile up at 0 and 1, both models use a binomial loss, which keeps forecasts between 0 and 1." },
  { short: "Why splits matter", unit: "Apple: September 2020 shares ÷ June 2020 shares", number: two(D.apple.median) + "×", text: `A split changes the share count without any trade. Apple split 4-for-1 in August 2020, so the typical holder's count rose ${two(D.apple.median)} times. Unadjusted, this reads as buying and the average fraction of Apple sold would be ${pct(D.apple.without_fix)}.` },
  { short: "Split undone", unit: "Apple: average fraction sold", number: pct(D.apple.with_fix), text: `Multiplying the June shares by 4 puts the typical holder back at 1×, and the average fraction sold is ${pct(D.apple.with_fix)}. <code>find_splits</code> detects splits like this from the holdings themselves.` },
];
makeScene("#split-scene", splitSteps, (k, box) => {
  const chart = { x: box.x, y: box.y + 20, w: box.w, h: box.h - 50 };
  if (k >= 2) {
    const h = histogram(appleBins(k === 3 ? 4 : 1), chart, k === 3 ? C.blue : C.white);
    return { places: h.places, labels: [0, 1, 2, 4, 6, 8].map((v) => ({ x: chart.x + (v / 8) * chart.w, y: chart.y + chart.h + 20, text: `${v}×` })) };
  }
  const h = histogram(targetBins, chart, (i) => (k === 1 ? (i === 21 ? C.orange : "#55555a") : i === 0 ? C.blue : C.white));
  const base = chart.y + chart.h + 20;
  const labels = [
    { x: h.tops[0].x, y: base, text: "0" }, { x: chart.x + chart.w / 2, y: base, text: "part sold, steps of 0.05" }, { x: h.tops[21].x, y: base, text: "1" },
    { x: h.tops[0].x, y: h.tops[0].y - 8, text: pct(targetBins[0] / O.rows, 0), colour: C.text },
    { x: h.tops[21].x, y: h.tops[21].y - 8, text: pct(targetBins[21] / O.rows, 0), colour: C.text },
  ];
  return { places: h.places, labels };
});

function calculate() {
  const now = Number($("#calc-now").value), next = Number($("#calc-next").value), factor = Number($("#calc-split").value);
  if (!(now > 0) || !(next >= 0)) { $("#calc-out").textContent = "enter share counts"; return; }
  const raw = 1 - next / (now * factor);
  let sold = Math.min(1, Math.max(0, raw));
  const note = raw < 0 ? " (bought more, so 0)" : sold > 0 && sold < 0.01 ? " (under 1%, so 0)" : "";
  if (sold < 0.01) sold = 0;
  $("#calc-out").textContent = `fraction sold = 1 − ${fmt(next)} / ${fmt(now * factor)} = ${sold.toFixed(3)}${note}`;
}
["#calc-now", "#calc-next", "#calc-split"].forEach((id) => { $(id).oninput = calculate; });
calculate();

/* ---------- 04 features ---------- */
const FEATURE_TEXT = {
  weight: "Position value ÷ portfolio value", value: "Position value, dollars", positions: "Number of stocks the manager holds",
  portfolio_value: "Total portfolio value, dollars", holders: "Managers holding the stock", last_sold: "Fraction of this position sold last quarter",
  crowd_sold: "Average sold by the stock's holders last quarter", last_return: "Stock's price change last quarter",
  is_new: "No record of the position last quarter", IS_AMENDED: "Filing includes an amendment", market_return: "Nasdaq return over the quarter",
  vix: "VIX at quarter end", vix_change: "Change in VIX over the quarter", yield_10y: "10-year Treasury yield",
  FILINGMANAGER_STATEORCOUNTRY: "Manager's state or country", INVESTMENTDISCRETION: "Who decides on the position",
};
$("#deciles").innerHTML = Object.entries(D.deciles).map(([name, d]) => {
  const top = Math.max(...Object.values(D.deciles).flatMap((x) => x.sold)), w = 20;
  const bars = d.sold.map((v, i) => (d.rows[i] ? `<rect class="hit" x="${i * w}" y="${80 - (v / top) * 76}" width="${w - 2}" height="${(v / top) * 76}" fill="${C.muted}" data-tip="group ${i + 1} of 10\naverage sold ${pct(v)}\n${fmt(d.rows[i])} rows"/>` : "")).join("");
  const seen = d.sold.filter((_, i) => d.rows[i]);
  return `<div><h5>${name}</h5><svg viewBox="0 0 200 80">${bars}<line class="gridline" x1="0" x2="200" y1="80" y2="80"/></svg><p class="source">${short(d.low)} to ${short(d.high)} · sold ${pct(Math.min(...seen), 0)} to ${pct(Math.max(...seen), 0)}</p></div>`;
}).join("");

$("#features-answer").textContent = `The widest gaps between the lowest and highest group are in ${listed(spread.slice(0, 3).map((s) => s[0]))}. Market variables differ little between groups.`;

$("#feature-table tbody").innerHTML = [...M.skewed, ...M.numeric, ...M.categorical].map((name) => {
  const scaling = M.skewed.includes(name) ? "log, standardise" : M.numeric.includes(name) ? "standardise" : "one-hot";
  const missing = name in D.missing ? pct(D.missing[name]) : "";
  return `<tr><td><code>${plainName(name)}</code></td><td>${FEATURE_TEXT[name]}</td><td class="n">${missing}</td><td>${scaling}</td></tr>`;
}).join("");

$("#skew").innerHTML = `<div class="skew-row"><span></span><span>as recorded</span><span>after signed log</span></div>` +
  Object.entries(D.skew).map(([name, s]) => `<div class="skew-row"><span>${name}</span>${spark(s.raw, C.muted, 40)}${spark(s.log, C.blue, 40)}</div>`).join("");

/* ---------- 05 models ---------- */
$("#splitbar").innerHTML = `<div>Training: ${fmt(D.split.train_managers)} managers (80%)</div><div>Test: ${fmt(D.split.test_managers)} managers, ${short(D.split.test_rows)} rows</div>`;

const EXAMPLES = [
  ["New position", (r) => r.is_new],
  ["Kept last quarter", (r) => !r.is_new && r.last_sold === 0],
  ["Trimmed last quarter", (r) => !r.is_new && r.last_sold > 0.05 && r.last_sold < 0.5],
  ["Mostly sold last quarter", (r) => !r.is_new && r.last_sold >= 0.5],
].map(([label, test]) => [label, D.examples.find(test)]).filter(([, row]) => row);
let position = { ...EXAMPLES[0][1] };

const INPUTS = [
  ["last_sold", "Sold last quarter", 0, 1, false, true],
  ["crowd_sold", "Others sold last quarter", 0, 1, false, true],
  ["holders", "Managers holding it", 0, 4, true, false],
  ["value", "Position value, $", 3, 10, true, false],
  ["portfolio_value", "Portfolio value, $", 7, 12, true, false],
  ["positions", "Stocks held", 0, 3.7, true, false],
];
function drawInputs() {
  $("#inputs").innerHTML = INPUTS.map(([name, label, min, max, log, percent]) => {
    const v = position[name];
    const at = log ? Math.log10(Math.max(1, v ?? 1)) : v ?? 0;
    const shown = isMissing(v) ? "none" : percent ? pct(v, 0) : short(v);
    return `<label data-name="${name}"><span>${label} <output>${shown}</output></span><input type="range" min="${min}" max="${max}" step="0.01" value="${at}"></label>`;
  }).join("");
  $("#inputs").querySelectorAll("label").forEach((el) => {
    const [name, , , , log, percent] = INPUTS.find((i) => i[0] === el.dataset.name);
    el.querySelector("input").oninput = (e) => {
      const v = log ? Math.pow(10, Number(e.target.value)) : Number(e.target.value);
      position[name] = v;
      if (name === "last_sold") position.is_new = 0;
      el.querySelector("output").textContent = percent ? pct(v, 0) : short(v);
      drawModels();
    };
  });
}

/* Each bar starts where the one above ends */
function waterfall() {
  const parts = glmParts(position).sort((a, b) => Math.abs(b[1]) - Math.abs(a[1]));
  const rest = parts.slice(8).reduce((s, p) => s + p[1], 0);
  const rows = [["intercept", M.intercept], ...parts.slice(0, 8).map((p) => [plainName(p[0]), p[1]]), ["other 8", rest]];
  let sum = 0;
  const steps = rows.map(([name, v]) => { const from = sum; sum += v; return [name, v, from, sum]; });
  const all = steps.flatMap((s) => [s[2], s[3]]).concat(0);
  const el = $("#waterfall"), w = el.clientWidth || 560, x = scale(Math.min(...all) - 0.1, Math.max(...all) + 0.1, 120, w - 56);
  const bars = steps.map(([name, v, from, to], i) => {
    const y = i * 22;
    const colour = i === 0 ? C.muted : v > 0 ? C.orange : C.blue;
    return `<text x="112" y="${y + 14}" text-anchor="end">${name}</text><rect x="${Math.min(x(from), x(to))}" y="${y + 4}" width="${Math.max(1, Math.abs(x(to) - x(from)))}" height="14" fill="${colour}"/><text x="${w}" y="${y + 14}" text-anchor="end">${i && v >= 0 ? "+" : ""}${v.toFixed(2)}</text><line class="gridline" x1="${x(to)}" x2="${x(to)}" y1="${y + 18}" y2="${y + 26}"/>`;
  }).join("");
  const foot = steps.length * 22 + 6;
  el.innerHTML = `<svg viewBox="0 0 ${w} ${foot + 20}">${bars}<line x1="${x(0)}" x2="${x(0)}" y1="0" y2="${foot}" stroke="${C.line}" stroke-dasharray="3 3"/><text x="112" y="${foot + 14}" text-anchor="end" class="strong">total</text><text x="${x(sum)}" y="${foot + 14}" text-anchor="middle" class="strong">${sum.toFixed(2)}</text></svg>`;
}

function curve() {
  const el = $("#logistic"), w = el.clientWidth || 380, h = 200;
  const z = glmSum(position), x = scale(-6, 4, 34, w - 8), y = scale(0, 1, h - 20, 8);
  let d = "";
  for (let v = -6; v <= 4.001; v += 0.2) d += `${d ? "L" : "M"}${x(v).toFixed(1)},${y(sigmoid(v)).toFixed(1)}`;
  const at = Math.min(4, Math.max(-6, z));
  const axis = [0, 0.5, 1].map((v) => `<line class="gridline" x1="34" x2="${w}" y1="${y(v)}" y2="${y(v)}"/><text x="28" y="${y(v) + 4}" text-anchor="end">${v}</text>`).join("");
  const ticks = [-6, -4, -2, 0, 2, 4].map((v) => `<text x="${x(v)}" y="${h - 4}" text-anchor="middle">${v}</text>`).join("");
  el.innerHTML = `<svg viewBox="0 0 ${w} ${h}">${axis}${ticks}<path d="${d}" fill="none" stroke="${C.muted}" stroke-width="1.5"/><path d="M${x(at)},${y(0)}V${y(sigmoid(z))}H34" fill="none" stroke="${C.blue}" stroke-dasharray="3 3"/><circle cx="${x(at)}" cy="${y(sigmoid(z))}" r="5" fill="${C.blue}"/></svg>`;
  $("#forecasts").innerHTML = `<div>GLM forecast<b style="color:${C.blue}">${pct(sigmoid(z))}</b></div><div>LightGBM forecast<b style="color:${C.orange}">${pct(lgbm(position))}</b></div>`;
}

/* Draw one tree: a leaf takes a column, a question sits between its two answers */
function drawTree(k) {
  let leaves = 0, deepest = 0;
  const lines = [], boxes = [], steps = [];
  function place(node, depth, onPath) {
    deepest = Math.max(deepest, depth);
    const y = depth * 64 + 20;
    if (!Array.isArray(node)) {
      const x = leaves++ * 62 + 32;
      boxes.push(`<rect x="${x - 26}" y="${y - 11}" width="52" height="22" rx="11" fill="${onPath ? C.orange : "#141416"}" stroke="${onPath ? C.orange : C.line}"/><text x="${x}" y="${y + 4}" text-anchor="middle" style="fill:${onPath ? "#000" : C.muted}">${node >= 0 ? "+" : ""}${node.toFixed(3)}</text>`);
      return x;
    }
    const left = goesLeft(node, position), q = question(node);
    if (M.columns[node[0]] in D.missing) q[goesLeft(node, {}) ? "yes" : "no"] += " \u2205";
    if (onPath) {
      const v = column(position, node[0]), oneHot = M.columns[node[0]].includes("=");
      steps.push(oneHot ? `${q.name} ${v ? "yes" : "no"}` : `${q.name} ${q.rule}? ${left ? "yes" : "no"} (here ${Number.isNaN(v) ? "missing" : short(v)})`);
    }
    const xs = [place(node[4], depth + 1, onPath && left), place(node[5], depth + 1, onPath && !left)];
    const x = (xs[0] + xs[1]) / 2;
    [[xs[0], q.yes, onPath && left], [xs[1], q.no, onPath && !left]].forEach(([to, word, lit]) => {
      const stroke = lit ? C.orange : "#34343a";
      lines.push(`<path d="M${x},${y + 16}C${x},${y + 40} ${to},${y + 30} ${to},${y + 50}" fill="none" stroke="${stroke}" stroke-width="${lit ? 2.5 : 1}"/><text x="${(x + to) / 2}" y="${y + 36}" text-anchor="middle"${lit ? ' class="strong"' : ""}>${word}</text>`);
    });
    boxes.push(`<rect x="${x - 55}" y="${y - 16}" width="110" height="32" rx="3" fill="#141416" stroke="${onPath ? C.orange : C.line}"/><text x="${x}" y="${q.rule ? y - 3 : y + 4}" text-anchor="middle" class="strong">${q.name}</text><text x="${x}" y="${y + 11}" text-anchor="middle">${q.rule}</text>`);
    return x;
  }
  const root = place(M.trees[k - 1], 0, true);
  const w = leaves * 62 + 4, h = deepest * 64 + 40;
  $("#tree").innerHTML = `<svg viewBox="0 0 ${w} ${h}" style="min-width:${Math.min(w, 980)}px;max-width:${w * 1.2}px;margin:0 auto">${lines.join("")}${boxes.join("")}</svg>`;
  // On a narrow screen start with the first question in view
  const view = $("#tree");
  view.scrollLeft = (root / w) * view.firstChild.clientWidth - view.clientWidth / 2;
  const leaf = walk(M.trees[k - 1], position), total = lgbmSum(position, k);
  $("#path").innerHTML = steps.map((s) => `<li>${s}</li>`).join("") + `<li>leaf value ${leaf >= 0 ? "+" : ""}${leaf.toFixed(4)}</li>`;
  $("#tree-number").textContent = `${k} of ${M.trees.length}`;
  $("#tree-sum").innerHTML = `this tree adds <b>${leaf >= 0 ? "+" : ""}${leaf.toFixed(4)}</b> · log-odds after tree ${k} <b>${total.toFixed(3)}</b> · forecast <b>${pct(sigmoid(total))}</b>`;
}

function boosting(k) {
  let sum = 0;
  const after = M.trees.map((t) => sigmoid((sum += walk(t, position))));
  lineChart($("#boosting"), after.map((_, i) => String(i + 1)), [
    { name: "up to the tree shown", colour: C.orange, values: after.map((v, i) => (i < k ? v : null)) },
    { name: "later trees", colour: "#45454a", values: after.map((v, i) => (i >= k - 1 ? v : null)), dash: true },
  ], { min: Math.min(...after) * 0.9, max: Math.max(...after) * 1.1, format: (v) => pct(v), height: 210 });
}

const range = $("#tree-range");
range.max = M.trees.length;
function showTree(k) {
  range.value = Math.min(M.trees.length, Math.max(1, k));
  drawTree(Number(range.value));
  boosting(Number(range.value));
}
range.oninput = () => showTree(Number(range.value));
$("#tree-prev").onclick = () => showTree(Number(range.value) - 1);
$("#tree-next").onclick = () => showTree(Number(range.value) + 1);

function drawModels() {
  waterfall();
  curve();
  showTree(Number(range.value));
}
EXAMPLES.forEach(([label, row], i) => {
  const b = document.createElement("button");
  b.className = "btn"; b.textContent = label;
  b.onclick = () => {
    position = { ...row };
    [...$("#examples").children].forEach((x, j) => x.setAttribute("aria-pressed", i === j));
    drawInputs();
    drawModels();
  };
  $("#examples").append(b);
});

function tuningTable(model) {
  const rows = D.tuning[model], keys = Object.keys(rows[0]).filter((k) => k !== "mse");
  const best = Math.min(...rows.map((r) => r.mse));
  $(`#tune-${model}`).innerHTML = `<thead><tr>${keys.map((k) => `<th class="n">${k}</th>`).join("")}<th class="n">${model.toUpperCase()} MSE</th></tr></thead><tbody>` +
    rows.map((r) => `<tr class="${r.mse === best ? "best" : ""}">${keys.map((k) => `<td class="n">${r[k]}</td>`).join("")}<td class="n">${r.mse.toFixed(5)}</td></tr>`).join("") + "</tbody>";
}
tuningTable("glm");
tuningTable("lgbm");

/* ---------- 06 results ---------- */
$("#results-answer").textContent = `On managers never seen in training, mean squared error falls from ${MET.baseline.mse.toFixed(3)} (training average) to ${MET.glm.mse.toFixed(3)} (GLM) and ${MET.lgbm.mse.toFixed(3)} (LightGBM). Most of the variation stays unexplained.`;
const MEASURES = [["mse", "Mean squared error", "low"], ["mae", "Mean absolute error", "low"], ["deviance", "Binomial deviance", "low"], ["gini", "Gini", "high"], ["exit_auc", "Exit AUC", "high"], ["any_auc", "Any-sale AUC", "high"], ["predicted", "Average forecast", ""], ["actual", "Average outcome", ""]];
$("#metrics").innerHTML = `<thead><tr><th>Measure</th><th class="n">Baseline</th><th class="n">GLM</th><th class="n">LightGBM</th></tr></thead><tbody>` +
  MEASURES.map(([key, label, better]) => `<tr><td>${label}${better ? ` <code>${better} is better</code>` : ""}</td>${["baseline", "glm", "lgbm"].map((m) => `<td class="n">${MET[m][key].toFixed(3)}</td>`).join("")}</tr>`).join("") + "</tbody>";

const tenthsX = D.calibration.glm.map((_, i) => String(i + 1));
const points = D.lorenz.glm.map((_, i) => `${i}%`);
function resultCharts() {
  lineChart($("#calibration"), tenthsX, [
    { name: "GLM forecast", colour: C.blue, values: D.calibration.glm.map((p) => p[0]), dash: true },
    { name: "GLM actual", colour: C.blue, values: D.calibration.glm.map((p) => p[1]) },
    { name: "LightGBM forecast", colour: C.orange, values: D.calibration.lgbm.map((p) => p[0]), dash: true },
    { name: "LightGBM actual", colour: C.orange, values: D.calibration.lgbm.map((p) => p[1]) },
  ], { min: 0, ticks: 10, height: 250 });
  lineChart($("#lorenz"), points, [
    { name: "perfect ranking", colour: C.muted, values: D.lorenz.perfect, dash: true },
    { name: "no skill", colour: "#45454a", values: points.map((_, i) => i / 100) },
    { name: "GLM", colour: C.blue, values: D.lorenz.glm },
    { name: "LightGBM", colour: C.orange, values: D.lorenz.lgbm },
  ], { min: 0, max: 1, ticks: 101 / 20, height: 300 });
  const top = rank("lgbm").slice(0, 8).map((r) => r[0]);
  barPairs($("#importance"), top.map(plainName), [
    { name: "GLM", colour: C.blue, values: top.map((n) => Math.max(0, D.importance.glm[n])) },
    { name: "LightGBM", colour: C.orange, values: top.map((n) => Math.max(0, D.importance.lgbm[n])) },
  ]);
  $("#dependence").innerHTML = Object.keys(D.dependence).map(() => "<div></div>").join("");
  Object.entries(D.dependence).forEach(([name, d], i) => {
    const cell = $("#dependence").children[i];
    cell.innerHTML = `<h5>${plainName(name)}</h5><div></div>`;
    const series = [{ name: "GLM", colour: C.blue, values: d.glm }, { name: "LightGBM", colour: C.orange, values: d.lgbm }];
    const options = { height: 200, ticks: 3 };
    if (d.numeric) lineChart(cell.lastChild, d.x.map(short), series, options);
    else barChart(cell.lastChild, d.x.slice(0, 6), series.map((s) => ({ ...s, values: s.values.slice(0, 6) })), options);
  });
}

/* ---------- 07 conclusions ---------- */
const lead = (model) => listed(rank(model).slice(0, 3).map((r) => plainName(r[0])));
$("#c-signals").textContent = `LightGBM relies most on ${lead("lgbm")}. The GLM relies most on ${lead("glm")}.`;
$("#c-weak").textContent = `The LightGBM AUC for telling any sale from none is ${two(MET.lgbm.any_auc)}, close to the 0.50 of a coin toss. Client withdrawals, risk limits and news are not in the filings.`;

function drawReport() {
  drawModels();
  resultCharts();
}
$("#examples").children[0].click();
resultCharts();
let resizing;
addEventListener("resize", () => { clearTimeout(resizing); resizing = setTimeout(drawReport, 200); });

/* Top bar: progress and current section */
const links = [...document.querySelectorAll("nav .links a")];
const sections = links.map((a) => $(a.getAttribute("href")));
function place() {
  let current = -1;
  sections.forEach((s, i) => { if (s.getBoundingClientRect().top < innerHeight * 0.3) current = i; });
  links.forEach((a, i) => a.classList.toggle("on", i === current));
  $("#progress").style.width = (100 * scrollY) / (document.documentElement.scrollHeight - innerHeight) + "%";
}
addEventListener("scroll", place, { passive: true });
place();
