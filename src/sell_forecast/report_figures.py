"""Make the data figures used in the report: pixi run figures."""

import matplotlib.pyplot as plt
import polars as pl

from sell_forecast.config import PROJECT_ROOT, load_config

FIGURES = PROJECT_ROOT / "figures"


def save(name: str) -> None:
    """Save the current figure in the figures folder."""
    plt.tight_layout()
    plt.savefig(FIGURES / name, dpi=200)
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
    bars = plt.bar(shares.columns, shares.row(0))
    plt.bar_label(bars, labels=[f"{v:.0%}" for v in shares.row(0)])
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
    plt.figure(figsize=(8, 4))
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
    _, axes = plt.subplots(1, 2, figsize=(10, 4), sharey=True)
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
    bars = plt.bar(means["last quarter"], means["fraction_sold"])
    plt.bar_label(bars, fmt="%.2f")
    plt.title("New positions are sold the most")
    plt.xlabel("What happened to the position last quarter")
    plt.ylabel("Average fraction sold")
    save("last_quarter.png")


if __name__ == "__main__":
    FIGURES.mkdir(exist_ok=True)
    data = pl.scan_parquet(PROJECT_ROOT / load_config()["paths"]["prepared"])
    for plot in [plot_target, plot_quarters, plot_features, plot_history]:
        plot(data)
        print("done", plot.__name__)
