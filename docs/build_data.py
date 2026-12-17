"""Write the website's data files: summaries of the real data and the saved models.

Run from the project folder, after training:
    pixi run site              (all data, about half an hour)
    pixi run site --preview    (a few managers, for design checks)

Only totals, averages and model parameters are written. No manager is named.
"""

import json
import re
import sys
from datetime import date
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import polars as pl
from scipy.special import xlogy
from sklearn.metrics import roc_auc_score
from sklearn.model_selection import train_test_split

from sell_forecast.config import PROJECT_ROOT, load_config
from sell_forecast.data import load_data
from sell_forecast.features import make_target
from sell_forecast.preprocessing import (
    apply_amendments,
    clean_filings,
    clean_quarter,
    find_splits,
)

PREVIEW = "--preview" in sys.argv
OUT = Path(__file__).parent / "data"
config = load_config()
seed = config["model"]["random_state"]
rng = np.random.default_rng(seed)
y_col = pl.col("fraction_sold")

everything = pl.scan_parquet(PROJECT_ROOT / config["paths"]["prepared"])
managers = everything.select("CIK").unique().sort("CIK").collect()["CIK"].to_list()
train_ids, test_ids = train_test_split(
    managers, test_size=config["model"]["test_size"], random_state=seed
)
data = everything
if PREVIEW:
    data = everything.filter(pl.col("CIK").is_in(train_ids[:240] + test_ids[:60]))
payload: dict = {"preview": PREVIEW}


def step(text: str) -> None:
    """Show progress."""
    print(text, flush=True)


step("overview")
payload["overview"] = (
    data.select(
        rows=pl.len(),
        managers=pl.col("CIK").n_unique(),
        stocks=pl.col("CUSIP").n_unique(),
        kept=(y_col == 0).mean(),
        partly=((y_col > 0) & (y_col < 1)).mean(),
        sold=(y_col == 1).mean(),
        mean=y_col.mean(),
    )
    .collect()
    .to_dicts()[0]
)
payload["split"] = {"train_managers": len(train_ids), "test_managers": len(test_ids)}

# Bin 0 is "nothing sold", bin 21 is "everything sold", 1 to 20 are steps of 5%
bins = (
    pl.when(y_col == 0)
    .then(0)
    .when(y_col == 1)
    .then(21)
    .otherwise((y_col * 20).floor() + 1)
)
payload["histogram"] = (
    data.group_by(bins.cast(pl.Int32).alias("bin")).len().sort("bin").collect().rows()
)

step("Apple split")
amended = apply_amendments(clean_filings())
june = clean_quarter(amended, date(2020, 6, 30))
september = clean_quarter(amended, date(2020, 9, 30))
apple = pl.col("CUSIP") == "037833100"
both = june.filter(apple).join(september.filter(apple), on="CIK", suffix="_NEXT")
ratio = both.select(pl.col("SSHPRNAMT_NEXT") / pl.col("SSHPRNAMT")).collect()
counts, edges = np.histogram(ratio.to_series().clip(0, 8).to_numpy(), 160, (0, 8))
splits = find_splits(june, september)
payload["apple"] = {"counts": counts.tolist(), "median": ratio.to_series().median()}
for label, used in [("with_fix", splits), ("without_fix", splits.clear())]:
    target = make_target(june, september, used).filter(apple)
    payload["apple"][label] = target.select(y_col.mean()).collect().item()
del amended, june, september

step("features")
NUMBERS = [
    "weight",
    "value",
    "positions",
    "portfolio_value",
    "holders",
    "last_sold",
    "crowd_sold",
    "last_return",
    "market_return",
    "vix",
    "vix_change",
    "yield_10y",
]
SKEWED = ["value", "portfolio_value", "positions", "holders", "last_return"]
deciles, edges_of, missing, skew = {}, {}, {}, {}
for name in NUMBERS:
    column = data.select(name, "fraction_sold").collect()
    missing[name] = column[name].null_count() / len(column)
    column = column.drop_nulls(name)
    values = column[name].to_numpy()
    cuts = np.quantile(values, np.arange(1, 10) / 10)
    edges_of[name] = cuts
    group = np.searchsorted(cuts, values, side="left")
    total = np.bincount(group, weights=column["fraction_sold"].to_numpy(), minlength=10)
    size = np.bincount(group, minlength=10)
    deciles[name] = {
        "sold": (total / np.maximum(size, 1)).tolist(),
        "rows": size.tolist(),
        "cuts": cuts.tolist(),
        "low": float(values.min()),
        "high": float(values.max()),
    }
    if name in SKEWED:
        logged = np.sign(values) * np.log1p(np.abs(values))
        skew[name] = {
            "raw": np.histogram(values, 40)[0].tolist(),
            "log": np.histogram(logged, 40)[0].tolist(),
        }
    del column, values
payload.update(deciles=deciles, missing=missing, skew=skew)

step("data cube for the dashboard")
quarters = data.select("PERIODOFREPORT").unique().collect().to_series().sort()
payload["quarters"] = [str(q) for q in quarters]
history = (
    pl.when(pl.col("last_sold").is_null())
    .then(0)
    .when(pl.col("last_sold") == 0)
    .then(1)
    .otherwise(2)
)


def tenth(name: str) -> pl.Expr:
    """Which tenth (0 to 9) of all rows a value falls in."""
    cuts = edges_of[name]
    above = [(pl.col(name) > float(c)).cast(pl.Int32) for c in cuts]
    return pl.sum_horizontal(above)


models = {
    name: joblib.load(PROJECT_ROOT / "data" / f"{name}.joblib")
    for name in ["glm", "lgbm"]
}
features = list(models["glm"].feature_names_in_)
CATEGORICAL = ["FILINGMANAGER_STATEORCOUNTRY", "INVESTMENTDISCRETION"]
test_set = set(test_ids)
cube: list = []
chunks: list = []
actual: list = []
predicted: dict = {"glm": [], "lgbm": []}
for number, quarter in enumerate(quarters):
    frame = data.filter(pl.col("PERIODOFREPORT") == quarter).collect()
    frame = frame.with_columns(
        history=history, size=tenth("weight"), popular=tenth("holders")
    )
    keys = ["history", "size", "popular"]
    groups = frame.group_by(keys).agg(
        n=pl.len(),
        sum=y_col.sum(),
        exits=(y_col == 1).sum(),
        any=(y_col > 0).sum(),
    )
    test = frame.filter(pl.col("CIK").is_in(test_set))
    X = test[features].to_pandas()
    X = X.astype({c: "float64" for c in X.select_dtypes(["number", "bool"])})
    X = X.astype({c: "category" for c in CATEGORICAL})
    y = test["fraction_sold"].to_numpy()
    for name, model in models.items():
        predicted[name].append(model.predict(X))
    scored = test.select(keys).with_columns(
        y=pl.Series(y),
        glm=pl.Series(predicted["glm"][-1]),
        lgbm=pl.Series(predicted["lgbm"][-1]),
    )
    scored = scored.group_by(keys).agg(
        tn=pl.len(),
        ty=pl.col("y").sum(),
        tg=pl.col("glm").sum(),
        tl=pl.col("lgbm").sum(),
    )
    joined = groups.join(scored, on=keys, how="left").fill_null(0)
    cube.extend(
        [number, *row[:4], round(row[4]), row[5], row[6], row[7]]
        + [round(v) for v in row[8:]]
        for row in joined.sort(keys).iter_rows()
    )
    chunks.append(X)
    actual.append(y)
    step(f"  {quarter}")
payload["cube"] = cube

step("results")
y = np.concatenate(actual)
predicted = {name: np.concatenate(p) for name, p in predicted.items()}
payload["split"]["test_rows"] = len(y)
train_mean = (
    data.filter(pl.col("CIK").is_in(train_ids)).select(y_col.mean()).collect().item()
)


def gini(truth: np.ndarray, ranking: np.ndarray) -> float:
    """Gini coefficient of the actual values when sorted by the ranking."""
    cumulative = np.cumsum(truth[np.argsort(ranking)]) / truth.sum()
    return 1 - 2 * cumulative.mean()


metrics: dict = {}
calibration: dict = {}
lorenz: dict = {}
scores: dict = {"baseline": np.full(len(y), train_mean), **predicted}
for name, pred in scores.items():
    metrics[name] = {
        "mse": np.mean((y - pred) ** 2),
        "mae": np.mean(np.abs(y - pred)),
        "deviance": 2
        * np.mean(xlogy(y, y / pred) + xlogy(1 - y, (1 - y) / (1 - pred))),
        "gini": 0 if name == "baseline" else gini(y, pred) / gini(y, y),
        "exit_auc": roc_auc_score(y == 1, pred),
        "any_auc": roc_auc_score(y > 0, pred),
        "predicted": pred.mean(),
        "actual": y.mean(),
    }
points = np.linspace(0, len(y) - 1, 101).astype(int)
for name, pred in predicted.items():
    cuts = np.quantile(pred, np.arange(1, 10) / 10)
    group = np.searchsorted(cuts, pred, side="left")
    size = np.maximum(np.bincount(group, minlength=10), 1)
    calibration[name] = list(
        zip(
            (np.bincount(group, weights=pred, minlength=10) / size).tolist(),
            (np.bincount(group, weights=y, minlength=10) / size).tolist(),
        )
    )
    lorenz[name] = (np.cumsum(y[np.argsort(pred)])[points] / y.sum()).tolist()
lorenz["perfect"] = (np.cumsum(np.sort(y))[points] / y.sum()).tolist()
payload.update(metrics=metrics, calibration=calibration, lorenz=lorenz)

step("importance: shuffle one column over all test rows, once")
lengths = [len(c) for c in chunks]
starts = np.cumsum([0, *lengths])
base = {n: float(np.sqrt(np.mean((y - p) ** 2))) for n, p in predicted.items()}
importance: dict = {"glm": {}, "lgbm": {}}
for feature in features:
    column = pd.concat([c[feature] for c in chunks], ignore_index=True)
    shuffled = column.sample(frac=1, random_state=seed).array
    squared = {"glm": 0.0, "lgbm": 0.0}
    for chunk, truth, start, end in zip(chunks, actual, starts[:-1], starts[1:]):
        original = chunk[feature]
        chunk[feature] = shuffled[start:end]
        for name, model in models.items():
            squared[name] += float(np.sum((truth - model.predict(chunk)) ** 2))
        chunk[feature] = original
    for name in models:
        importance[name][feature] = np.sqrt(squared[name] / len(y)) - base[name]
    del column, shuffled
    step(f"  {feature}")
payload["importance"] = importance

step("partial dependence on 100,000 random test rows")
fraction = min(1.0, 100_000 / len(y))
sample = pd.concat(
    [c.sample(frac=fraction, random_state=seed) for c in chunks], ignore_index=True
)
top = pd.Series(importance["lgbm"]).nlargest(5).index.tolist()
dependence = {}
for feature in top:
    is_number = feature not in CATEGORICAL
    if is_number:
        grid = np.unique(sample[feature].quantile(np.linspace(0.005, 0.995, 30)))
    else:
        grid = sample[feature].value_counts().index[:12].to_numpy()
    original = sample[feature]
    curves: dict = {"glm": [], "lgbm": []}
    for value in grid:
        sample[feature] = pd.Series([value] * len(sample), dtype=original.dtype)
        for name, model in models.items():
            curves[name].append(float(model.predict(sample).mean()))
    sample[feature] = original
    shown = [float(v) if is_number else str(v) for v in grid]
    dependence[feature] = {"numeric": is_number, "x": shown, **curves}
payload["dependence"] = dependence

step("stocks")
chosen = data.group_by("CUSIP").len().sort("len", descending=True).head(250).collect()
codes = chosen["CUSIP"].to_list()
names = (
    load_data("INFOTABLE")
    .with_columns(pl.col("CUSIP").str.to_uppercase())
    .filter(pl.col("CUSIP").is_in(codes))
    .group_by("CUSIP", "NAMEOFISSUER")
    .len()
    .sort("len", descending=True)
    .unique("CUSIP", keep="first", maintain_order=True)
    .collect()
)
names = dict(zip(names["CUSIP"], names["NAMEOFISSUER"]))
series = (
    data.filter(pl.col("CUSIP").is_in(codes))
    .group_by("CUSIP", "PERIODOFREPORT")
    .agg(n=pl.len(), sold=y_col.mean(), exits=(y_col == 1).mean())
    .collect()
)
position = {str(q): i for i, q in enumerate(quarters)}
# Two share classes can have the same name, so add the CUSIP to tell them apart
used = list(names.values())
stocks: dict[str, dict] = {}
for code in codes:
    name = names.get(code, code)
    if used.count(name) > 1:
        name = f"{name} ({code})"
    stocks[code] = {"name": name, "q": []}
for code, quarter, n, sold, exits in series.sort("PERIODOFREPORT").iter_rows():
    stocks[code]["q"].append(
        [position[str(quarter)], n, round(sold, 4), round(exits, 4)]
    )
payload["stocks"] = list(stocks.values())

step("model internals")
# Everything the browser needs to repeat both models exactly
glm, lgbm = models["glm"], models["lgbm"]
prep = glm.named_steps["preprocess"].named_transformers_
skewed = list(glm.named_steps["preprocess"].transformers_[0][2])
numeric = list(glm.named_steps["preprocess"].transformers_[1][2])
categorical = list(glm.named_steps["preprocess"].transformers_[2][2])
internals: dict = {
    "skewed": skewed,
    "numeric": numeric,
    "categorical": categorical,
    "impute": [*prep["skewed"][1].statistics_, *prep["numeric"][0].statistics_],
    "centre": [*prep["skewed"][2].mean_, *prep["numeric"][1].mean_],
    "scale": [*prep["skewed"][2].scale_, *prep["numeric"][1].scale_],
    "categories": [list(map(str, c)) for c in prep["categorical"].categories_],
    "intercept": float(glm.named_steps["model"].intercept_),
    "coef": list(map(float, glm.named_steps["model"].coef_)),
}
encoder = lgbm.named_steps["preprocess"].named_transformers_["categorical"]
internals["columns"] = (
    [
        f"{column}={value}"
        for column, values in zip(categorical, encoder.categories_)
        for value in values
    ]
    + skewed
    + numeric
)


def slim(node: dict) -> list | float:
    """A tree as nested lists: column, threshold, missing type, default left, children."""
    if "leaf_value" in node:
        return node["leaf_value"]
    return [
        node["split_feature"],
        node["threshold"],
        node["missing_type"],
        int(node["default_left"]),
        slim(node["left_child"]),
        slim(node["right_child"]),
    ]


booster = lgbm.named_steps["model"].booster_
internals["trees"] = [
    slim(tree["tree_structure"]) for tree in booster.dump_model()["tree_info"]
]
payload["model"] = internals

# Real rows with their Python predictions, so the browser maths can be checked
rows = chunks[-1].sample(min(40, len(chunks[-1])), random_state=seed)
examples = json.loads(
    rows.astype({c: "object" for c in CATEGORICAL}).to_json(orient="records")
)
for example, a, b in zip(
    examples, models["glm"].predict(rows), models["lgbm"].predict(rows)
):
    example["_glm"], example["_lgbm"] = float(a), float(b)
payload["examples"] = examples

step("tuning")
tuning = {}
for name in ["glm", "lgbm"]:
    path = PROJECT_ROOT / "data" / f"{name}_search.joblib"
    results = joblib.load(path).cv_results_
    tuning[name] = [
        {
            **{k.replace("model__", ""): v for k, v in params.items()},
            "mse": -float(score),
        }
        for params, score in zip(results["params"], results["mean_test_score"])
    ]
payload["tuning"] = tuning
payload["best"] = {
    name: {
        k: model.named_steps["model"].get_params()[k]
        for k in (
            ["alpha", "l1_ratio"]
            if name == "glm"
            else ["learning_rate", "n_estimators", "num_leaves", "min_child_weight"]
        )
    }
    for name, model in models.items()
}


def plain(value: object) -> object:
    """Turn numpy types into plain Python ones."""
    return value.item() if isinstance(value, np.generic) else str(value)


def write(name: str, code: str) -> None:
    """Save one script file. Each stays small enough for the repository."""
    text = re.sub(r'(?<![\w"])NaN(?![\w"])', "null", code)
    (OUT / f"{name}.js").write_text(text + "\n", encoding="utf-8")
    print("saved", name, round(len(text) / 1e3), "kB")


def dumps(value: object) -> str:
    """Compact JSON."""
    return json.dumps(value, default=plain, separators=(",", ":"))


OUT.mkdir(exist_ok=True)
rows = payload.pop("cube")
stocks_data = payload.pop("stocks")
model = {key: payload.pop(key) for key in ["model", "examples"]}
write("summary", f"window.DATA={dumps(payload)};DATA.cube=[];")
for part in range(4):
    write(f"cube{part + 1}", f"DATA.cube.push(...{dumps(rows[part::4])});")
write("stocks", f"DATA.stocks={dumps(stocks_data)};")
write("model", f"Object.assign(DATA,{dumps(model)});")
