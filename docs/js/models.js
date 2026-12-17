"use strict";
/* The two fitted models, repeated in the browser from their saved numbers. */
const M = D.model;
const sigmoid = (z) => 1 / (1 + Math.exp(-z));
const isMissing = (v) => v === null || v === undefined || Number.isNaN(v);
const asText = (v) => (isMissing(v) ? "nan" : String(v));
const plainName = (s) => s.replace("FILINGMANAGER_STATEORCOUNTRY", "state").replace("INVESTMENTDISCRETION", "discretion").replace("IS_AMENDED", "amended");

/* GLM: each feature's share of the log-odds */
function glmParts(row) {
  const names = [...M.skewed, ...M.numeric];
  const parts = names.map((name, i) => {
    let v = isMissing(row[name]) ? NaN : Number(row[name]);
    if (i < M.skewed.length && !Number.isNaN(v)) v = Math.sign(v) * Math.log1p(Math.abs(v));
    if (Number.isNaN(v)) v = M.impute[i];
    return [name, (M.coef[i] * (v - M.centre[i])) / M.scale[i]];
  });
  let at = names.length;
  M.categorical.forEach((name, i) => {
    const j = M.categories[i].indexOf(asText(row[name]));
    parts.push([name, j < 0 ? 0 : M.coef[at + j]]);
    at += M.categories[i].length;
  });
  return parts;
}
const glmSum = (row) => M.intercept + glmParts(row).reduce((s, p) => s + p[1], 0);
const glm = (row) => sigmoid(glmSum(row));

/* LightGBM: walk each tree and add up the leaves */
function column(row, i) {
  const name = M.columns[i];
  const at = name.indexOf("=");
  if (at >= 0) return asText(row[name.slice(0, at)]) === name.slice(at + 1) ? 1 : 0;
  return isMissing(row[name]) ? NaN : Number(row[name]);
}
function goesLeft(node, row) {
  const [i, threshold, missing, left] = node;
  let v = column(row, i);
  if (Number.isNaN(v) && missing !== "NaN") v = 0;
  if ((missing === "Zero" && Math.abs(v) < 1e-35) || (missing === "NaN" && Number.isNaN(v))) return !!left;
  return v <= threshold;
}
const walk = (node, row) => (Array.isArray(node) ? walk(node[goesLeft(node, row) ? 4 : 5], row) : node);
const lgbmSum = (row, trees = M.trees.length) => M.trees.slice(0, trees).reduce((s, t) => s + walk(t, row), 0);
const lgbm = (row, trees) => sigmoid(lgbmSum(row, trees));

/* A question as words. One-hot columns read better as "is it this state?" */
function question(node) {
  const name = M.columns[node[0]], at = name.indexOf("=");
  if (at >= 0) return { name: `${plainName(name.slice(0, at))} ${name.slice(at + 1)}?`, rule: "", yes: "no", no: "yes" };
  const limit = Math.abs(node[1]) < 1e-30 ? 0 : node[1];
  return { name: plainName(name), rule: `≤ ${short(limit)}`, yes: "yes", no: "no" };
}

/* The browser must reproduce Python's predictions */
console.log("largest difference from Python:", Math.max(...D.examples.map((r) => Math.max(Math.abs(glm(r) - r._glm), Math.abs(lgbm(r) - r._lgbm)))));
