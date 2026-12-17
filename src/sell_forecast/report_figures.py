"""Make the data figures used in the report: pixi run figures."""

import joblib
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import polars as pl
from matplotlib.axes import Axes
from matplotlib.patches import FancyBboxPatch

from sell_forecast.config import PROJECT_ROOT, load_config
from sell_forecast.feature_engineering import SignedLog
from sell_forecast.model_training import FEATURES, SKEWED, test_ids

FIGURES = PROJECT_ROOT / "figures"


def save(name: str) -> None:
    """Save the current figure in the figures folder."""
    plt.tight_layout()
    plt.savefig(FIGURES / name, dpi=250)
    plt.close()


def plot_target(data: pl.LazyFrame) -> None:
    """How much of a position is sold: most are not touched."""
    y = pl.col("fraction_sold")
    groups = {
        "Nothing": y == 0,
        "Up to 25%": (y > 0) & (y <= 0.25),
        "25% to 50%": (y > 0.25) & (y <= 0.5),
        "50% to 75%": (y > 0.5) & (y <= 0.75),
        "75% to 99%": (y > 0.75) & (y < 1),
        "Everything": y == 1,
    }
    shares = data.select(**{k: v.mean() for k, v in groups.items()}).collect()
    plt.figure(figsize=(3.4, 2.7))
    bars = plt.bar(shares.columns, shares.row(0))
    plt.xticks(rotation=30, ha="right")
    plt.bar_label(bars, labels=[f"{v:.0%}" for v in shares.row(0)])
    plt.ylim(0, 0.66)
    plt.title("Most positions are not sold at all")
    plt.xlabel("Fraction of the position sold by next quarter")
    plt.ylabel("Share of positions")
    save("target.png")


def plot_quarters(data: pl.LazyFrame) -> None:
    """How selling changes from quarter to quarter."""
    y = pl.col("fraction_sold")
    shares = (
        data.group_by("PERIODOFREPORT")
        .agg(partly=((y > 0) & (y < 1)).mean(), fully=(y == 1).mean())
        .sort("PERIODOFREPORT")
        .collect()
    )
    plt.figure(figsize=(6.8, 2.4))
    plt.plot(shares["PERIODOFREPORT"], shares["partly"], label="Partly sold")
    plt.plot(shares["PERIODOFREPORT"], shares["fully"], label="Fully sold")
    plt.title("Selling differs from quarter to quarter")
    plt.xlabel("Quarter")
    plt.ylabel("Share of positions")
    plt.ylim(0)
    plt.legend()
    save("quarters.png")


def plot_features(data: pl.LazyFrame) -> None:
    """Average selling by size of position and popularity of the stock."""
    y = pl.col("fraction_sold")
    titles = {
        "weight": "Larger positions are sold less",
        "holders": "Widely held stocks are sold less",
    }
    _, axes = plt.subplots(1, 2, figsize=(6.8, 2.4), sharey=True)
    for axis, (name, title) in zip(axes, titles.items()):
        group = (pl.col(name).rank("ordinal") * 10 / pl.len()).ceil()
        means = (
            data.select(name, y)
            .group_by(group.alias("group"))
            .agg(y.mean())
            .sort("group")
            .collect()
        )
        axis.bar(means["group"], means["fraction_sold"])
        axis.set(title=title, xlabel=f"{name}: tenths, 1 = smallest")
    axes[0].set_ylabel("Average fraction sold")
    save("size_and_popularity.png")


def plot_history(data: pl.LazyFrame) -> None:
    """Selling this quarter, by what happened last quarter."""
    last = (
        pl.when(pl.col("last_sold").is_null())
        .then(pl.lit("New position"))
        .when(pl.col("last_sold") == 0)
        .then(pl.lit("Kept"))
        .otherwise(pl.lit("Partly sold"))
    )
    means = (
        data.group_by(last.alias("last quarter"))
        .agg(pl.col("fraction_sold").mean())
        .sort("fraction_sold", descending=True)
        .collect()
    )
    plt.figure(figsize=(3.4, 2.7))
    bars = plt.bar(means["last quarter"], means["fraction_sold"])
    plt.bar_label(bars, fmt="%.2f")
    plt.ylim(0, 0.43)
    plt.title("New positions are sold the most")
    plt.xlabel("What happened to the position last quarter")
    plt.ylabel("Average fraction sold")
    save("last_quarter.png")


def box(axis: Axes, x: float, y: float, text: str) -> None:
    """Draw one labelled box of the workflow diagram."""
    shape = FancyBboxPatch(
        (x, y), 2.1, 0.8, boxstyle="round,pad=0.05", fc="#e8f0fa", ec="#1f4e79"
    )
    axis.add_patch(shape)
    axis.text(x + 1.05, y + 0.4, text, ha="center", va="center", fontsize=7.5)


def plot_workflow() -> None:
    """The steps from the raw files to the results."""
    top = [
        "54 SEC zip files\nand 3 FRED series",
        "Clean: filings,\nunits, splits",
        "Target and\n16 features",
        "prepared.parquet\n72.0m rows",
    ]
    bottom = [
        "Evaluate on\n2,543 test managers",
        "Train GLM and LGBM\non 10,168 managers",
        "Grid search on\n1,000 managers",
        "Split by manager\n80% / 20%",
    ]
    _, axis = plt.subplots(figsize=(6.8, 1.9))
    for i in range(4):
        box(axis, i * 2.7, 1.3, top[i])
        box(axis, i * 2.7, 0, bottom[i])
    arrow = {"arrowstyle": "->", "color": "#1f4e79"}
    for i in range(3):
        left, right = i * 2.7 + 2.18, i * 2.7 + 2.62
        axis.annotate("", (right, 1.7), (left, 1.7), arrowprops=arrow)
        axis.annotate("", (left, 0.4), (right, 0.4), arrowprops=arrow)
    axis.annotate("", (9.15, 0.88), (9.15, 1.22), arrowprops=arrow)
    axis.set(xlim=(-0.1, 10.3), ylim=(-0.1, 2.2))
    axis.axis("off")
    save("workflow.png")


def plot_skew(data: pl.LazyFrame) -> None:
    """The skewed features before and after the signed log."""
    _, axes = plt.subplots(2, len(SKEWED), figsize=(6.8, 2.9))
    for column, name in enumerate(SKEWED):
        values = data.select(name).drop_nulls().collect().to_numpy()
        for row, x in enumerate([values, SignedLog().fit_transform(values)]):
            axes[row, column].hist(x.ravel(), bins=40)
            axes[row, column].set_yticks([])
            axes[row, column].tick_params(axis="x", labelsize=6)
        axes[0, column].set_title(name)
    axes[0, 0].set_ylabel("raw")
    axes[1, 0].set_ylabel("signed log")
    save("skew.png")


def rank_correlations(data: pl.LazyFrame, columns: list[str]) -> np.ndarray:
    """Spearman correlations on rows with no missing value, one column at a time.

    Tied values get their average rank, so the row order does not matter.
    """
    complete = data.filter(pl.all_horizontal(pl.col(columns).is_not_null()))
    rows = complete.select(pl.len()).collect().item()
    scaled = np.empty((len(columns), rows), dtype="float32")
    for i, name in enumerate(columns):
        ranks = complete.select(pl.col(name).rank("average")).collect()
        x = ranks.to_series().to_numpy()
        scaled[i] = (x - x.mean()) / x.std()
    total = np.zeros((len(columns), len(columns)))
    for start in range(0, rows, 1_000_000):
        part = scaled[:, start : start + 1_000_000].astype("float64")
        total += part @ part.T
    return total / rows


def plot_correlations(data: pl.LazyFrame) -> None:
    """Rank correlations between the number features and the target."""
    columns = [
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
        "fraction_sold",
    ]
    corr = rank_correlations(data, columns)
    print(pd.Series(corr[-1], index=columns).round(3).to_string())
    plt.figure(figsize=(5.6, 4.6))
    plt.imshow(corr, vmin=-1, vmax=1, cmap="coolwarm")
    plt.xticks(range(len(columns)), columns, rotation=60, ha="right")
    plt.yticks(range(len(columns)), columns)
    for i in range(len(columns)):
        for j in range(len(columns)):
            plt.text(j, i, f"{corr[i, j]:.2f}", ha="center", va="center", fontsize=6)
    plt.colorbar()
    plt.title("Rank correlations")
    save("correlations.png")


def plot_tuning() -> None:
    """Best cross-validation error found at each value of each setting."""
    _, axes = plt.subplots(2, 3, figsize=(6.8, 3.8), sharey="row")
    panels = iter(axes.flat)
    for name in ["glm", "lgbm"]:
        search = joblib.load(PROJECT_ROOT / "data" / f"{name}_search.joblib")
        results = search.cv_results_
        table = pd.DataFrame(results["params"])
        table["mse"] = -results["mean_test_score"]
        for column in table.columns.drop("mse"):
            axis = next(panels)
            best = table.groupby(column)["mse"].min()
            axis.plot(best.index.astype(str), best.to_numpy(), marker="o")
            axis.set_title(f"{name.upper()}: {column.removeprefix('model__')}")
    for axis in axes[:, 0]:
        axis.set_ylabel("lowest CV MSE")
    save("tuning.png")


def plot_coefficients() -> None:
    """GLM coefficients of the number features, all on the same scale."""
    glm = joblib.load(PROJECT_ROOT / "data" / "glm.joblib")
    names = glm.named_steps["preprocess"].get_feature_names_out()
    coefficients = pd.Series(glm.named_steps["model"].coef_, index=names)
    coefficients = coefficients[~coefficients.index.str.startswith("categorical")]
    coefficients.index = coefficients.index.str.split("__").str[1]
    plt.figure(figsize=(3.4, 2.9))
    coefficients.sort_values().plot.barh()
    plt.title("GLM coefficients")
    plt.xlabel("effect of one standard deviation (log-odds)")
    save("coefficients.png")


def plot_test_results(data: pl.LazyFrame) -> None:
    """Ranking curve and selling over time on the test managers."""
    test = data.filter(pl.col("CIK").is_in(test_ids))
    test = test.select(["PERIODOFREPORT", "fraction_sold", *FEATURES])
    frame = test.collect().to_pandas()
    y = frame["fraction_sold"].to_numpy()
    _, (left, right) = plt.subplots(
        1, 2, figsize=(6.8, 2.7), gridspec_kw={"width_ratios": [1, 1.6]}
    )
    means = pd.DataFrame({"quarter": frame["PERIODOFREPORT"], "Actual": y})
    share = np.arange(1, len(y) + 1) / len(y)
    for name in ["glm", "lgbm"]:
        model = joblib.load(PROJECT_ROOT / "data" / f"{name}.joblib")
        pred = model.predict(frame[FEATURES])
        means[name.upper()] = pred
        # Rows sorted from the lowest to the highest prediction
        found = np.cumsum(y[np.argsort(pred)]) / y.sum()
        left.plot(share[::1000], found[::1000], label=name.upper())
    perfect = np.cumsum(np.sort(y)) / y.sum()
    left.plot(share[::1000], perfect[::1000], label="perfect", color="black", lw=0.8)
    left.plot([0, 1], [0, 1], "--", color="grey", label="random")
    left.set(xlabel="share of rows, lowest first", ylabel="share of all selling")
    left.legend(fontsize=6)
    means.groupby("quarter").mean().plot(ax=right, lw=1.2)
    right.set(xlabel="quarter", ylabel="average fraction sold")
    right.legend(fontsize=6)
    save("test_results.png")


if __name__ == "__main__":
    FIGURES.mkdir(exist_ok=True)
    plt.rcParams.update({"font.size": 8})
    data = pl.scan_parquet(PROJECT_ROOT / load_config()["paths"]["prepared"])
    plot_workflow()
    plot_tuning()
    plot_coefficients()
    for plot in [
        plot_target,
        plot_quarters,
        plot_features,
        plot_history,
        plot_skew,
        plot_correlations,
        plot_test_results,
    ]:
        plot(data)
        print("done", plot.__name__, flush=True)
