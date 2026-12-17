"use strict";
/* Small helpers and hand-drawn SVG charts. No libraries. */
const D = window.DATA;
const $ = (s) => document.querySelector(s);
const C = { blue: "#5aa2f0", orange: "#e8793a", white: "#ededea", muted: "#94948f", line: "#232325", text: "#ededea" };
const fmt = (n) => Math.round(n).toLocaleString("en-GB");
const short = (n) => {
  const a = Math.abs(n);
  if (a >= 1e9) return (n / 1e9).toFixed(1) + "bn";
  if (a >= 1e6) return (n / 1e6).toFixed(1) + "m";
  if (a >= 1e3) return (n / 1e3).toFixed(1) + "k";
  return String(Number(n.toPrecision(3)));
};
const pct = (v, d = 1) => (100 * v).toFixed(d) + "%";
const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);
const quarterName = (s) => `${s.slice(0, 4)} Q${Math.ceil(Number(s.slice(5, 7)) / 3)}`;

/* One tooltip for every element with data-tip */
document.addEventListener("pointermove", (e) => {
  const at = e.target.closest ? e.target.closest("[data-tip]") : null;
  const tip = $("#tip");
  tip.hidden = !at;
  if (!at) return;
  tip.textContent = at.dataset.tip;
  tip.style.left = Math.min(e.clientX + 14, innerWidth - tip.offsetWidth - 8) + "px";
  tip.style.top = Math.min(e.clientY + 14, innerHeight - tip.offsetHeight - 8) + "px";
});

const legend = (series) => `<div class="legend">${series.map((s) => `<span><i style="background:${s.colour}"></i>${s.name}</span>`).join("")}</div>`;

function scale(d0, d1, r0, r1) {
  return (v) => r0 + ((v - d0) / (d1 - d0 || 1)) * (r1 - r0);
}

function yAxis(y, lo, hi, w, left, format) {
  return [0, 0.25, 0.5, 0.75, 1].map((t) => {
    const v = lo + t * (hi - lo);
    return `<line class="gridline" x1="${left}" x2="${w}" y1="${y(v)}" y2="${y(v)}"/><text x="${left - 6}" y="${y(v) + 4}" text-anchor="end">${format(v)}</text>`;
  }).join("");
}

/* Lines over shared x values. series: {name, colour, values, dash} */
function lineChart(el, labels, series, o = {}) {
  const w = el.clientWidth || 640, h = o.height || 250, left = 56, bottom = 24;
  const all = series.flatMap((s) => s.values).filter((v) => v != null);
  if (!all.length) { el.innerHTML = "<p class='lead'>No rows for this choice.</p>"; return; }
  const lo = o.min ?? Math.min(...all) * 0.95, hi = o.max ?? (Math.max(...all) * 1.05 || 1);
  const x = scale(0, labels.length - 1, left, w - 12), y = scale(lo, hi, h - bottom, 8);
  const format = o.format || ((v) => pct(v, 0));
  const paths = series.map((s) => {
    let d = "", pen = "M";
    s.values.forEach((v, i) => { if (v == null) { pen = "M"; return; } d += `${pen}${x(i).toFixed(1)},${y(v).toFixed(1)}`; pen = "L"; });
    return `<path d="${d}" fill="none" stroke="${s.colour}" stroke-width="2" ${s.dash ? 'stroke-dasharray="4 4"' : ""}/>`;
  }).join("");
  const room = Math.max(2, Math.min(o.ticks || 7, Math.floor(w / 70)));
  const every = Math.max(1, Math.ceil(labels.length / room));
  const ticks = labels.map((l, i) => (i % every ? "" : `<text x="${x(i)}" y="${h - 6}" text-anchor="middle">${esc(l)}</text>`)).join("");
  const step = (w - left) / Math.max(1, labels.length - 1);
  const hits = labels.map((l, i) => {
    const tip = [l, ...series.map((s) => `${s.name}: ${s.values[i] == null ? "none" : format(s.values[i])}`)].join("\n");
    return `<rect x="${x(i) - step / 2}" y="0" width="${step}" height="${h - bottom}" fill="transparent" data-tip="${esc(tip)}"/>`;
  }).join("");
  el.innerHTML = (series.length > 1 ? legend(series) : "") + `<svg viewBox="0 0 ${w} ${h}" role="img">${yAxis(y, lo, hi, w, left, format)}${ticks}${paths}${hits}</svg>`;
}

/* Vertical bars. series: {name, colour, values} */
function barChart(el, labels, series, o = {}) {
  const w = el.clientWidth || 640, h = o.height || 250, left = 56, bottom = 24;
  const all = series.flatMap((s) => s.values);
  const lo = o.min ?? 0, hi = o.max ?? (Math.max(...all) * 1.12 || 1);
  const y = scale(lo, hi, h - bottom, 8), format = o.format || ((v) => pct(v, 0));
  const band = (w - left) / labels.length, bar = (band * 0.76) / series.length;
  const bars = labels.map((l, i) => series.map((s, j) => {
    const v = s.values[i], top = y(Math.max(v, lo));
    return `<rect class="hit" x="${left + i * band + band * 0.12 + j * bar}" y="${top}" width="${Math.max(1, bar - 2)}" height="${Math.max(0, h - bottom - top)}" rx="2" fill="${s.colour}" data-tip="${esc(`${l}\n${s.name}: ${format(v)}`)}"/>`;
  }).join("") + `<text x="${left + i * band + band / 2}" y="${h - 6}" text-anchor="middle">${esc(l)}</text>`).join("");
  el.innerHTML = (series.length > 1 ? legend(series) : "") + `<svg viewBox="0 0 ${w} ${h}" role="img">${yAxis(y, lo, hi, w, left, format)}${bars}</svg>`;
}

/* Horizontal bars. Negative values go left of a middle line. */
function signedBars(el, items, o = {}) {
  const w = el.clientWidth || 640, row = 18, name = Math.min(200, w * 0.45);
  const most = Math.max(...items.map((i) => Math.abs(i[1])), 1e-9);
  const negative = items.some((i) => i[1] < 0);
  const zero = negative ? name + (w - name) / 2 : name;
  const unit = (negative ? (w - name) / 2 : w - name) - 10;
  const format = o.format || ((u) => u.toFixed(3));
  const rows = items.map(([label, v], i) => {
    const size = (Math.abs(v) / most) * unit, x = v < 0 ? zero - size : zero;
    return `<text x="${name - 8}" y="${i * row + 13}" text-anchor="end">${esc(label.replace("FILINGMANAGER_", ""))}</text><rect class="hit" x="${x}" y="${i * row + 3}" width="${Math.max(1, size)}" height="${row - 6}" rx="2" fill="${v < 0 ? C.blue : o.colour || C.orange}" data-tip="${esc(`${label}: ${format(v)}`)}"/>`;
  }).join("");
  el.innerHTML = `<svg viewBox="0 0 ${w} ${items.length * row + 6}" role="img">${rows}</svg>`;
}

/* Horizontal bars, one per series under each label */
function barPairs(el, labels, series) {
  const w = el.clientWidth || 560, name = 110, row = 14 * series.length + 8;
  const most = Math.max(...series.flatMap((s) => s.values), 1e-12);
  const rows = labels.map((label, i) => {
    const bars = series.map((s, j) => `<rect class="hit" x="${name}" y="${i * row + 4 + j * 13}" width="${Math.max(1, (s.values[i] / most) * (w - name - 8))}" height="11" fill="${s.colour}" data-tip="${esc(`${label}\n${s.name}: ${s.values[i].toFixed(4)}`)}"/>`).join("");
    return `<text x="${name - 8}" y="${i * row + row / 2 + 3}" text-anchor="end">${esc(label)}</text>${bars}`;
  }).join("");
  el.innerHTML = legend(series) + `<svg viewBox="0 0 ${w} ${labels.length * row}">${rows}</svg>`;
}
