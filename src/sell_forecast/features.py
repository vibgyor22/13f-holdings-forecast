"""Build the target and the model features."""

import io
import urllib.request
from pathlib import Path

import polars as pl

from sell_forecast.config import PROJECT_ROOT, load_config
from sell_forecast.preprocessing import (
    apply_amendments,
    clean_filings,
    clean_quarter,
    find_splits,
)


def make_target(
    now: pl.LazyFrame, after: pl.LazyFrame, splits: pl.LazyFrame
) -> pl.LazyFrame:
    """Add fraction_sold: the share of each position sold by next quarter."""
    # Only managers who filed next quarter, and stocks someone still holds
    filers = after.select("CIK").unique()
    held = after.select("CUSIP").unique()
    rows = now.join(filers, on="CIK").join(held, on="CUSIP")

    # Next quarter's shares, value and price flag, and the split factor (1 if no split)
    nxt = after.select(
        "CIK",
        "CUSIP",
        NEXT_SHARES="SSHPRNAMT",
        NEXT_VALUE="VALUE",
        NEXT_ODD="PRICE_ODD",
    )
    rows = rows.join(nxt, on=["CIK", "CUSIP"], how="left")
    rows = rows.join(splits, on="CUSIP", how="left")
    factor = pl.col("FACTOR").fill_null(1)

    # Compare like with like: this quarter's shares in next quarter's terms
    shares_now = pl.col("SSHPRNAMT") * factor
    sold = (1 - pl.col("NEXT_SHARES").fill_null(0) / shares_now).clip(0, 1)

    # Price change over the quarter, with the split undone (empty if a price looks wrong)
    price_now = pl.col("VALUE") / pl.col("SSHPRNAMT")
    price_next = pl.col("NEXT_VALUE") / pl.col("NEXT_SHARES")
    good = ~pl.col("PRICE_ODD") & ~pl.col("NEXT_ODD") & (pl.col("VALUE") > 0)
    stock_return = pl.when(good).then(price_next / price_now * factor - 1)
    return rows.with_columns(
        fraction_sold=pl.when(sold < 0.01).then(0).otherwise(sold),
        stock_return=stock_return,
    )


def add_features(rows: pl.LazyFrame, last: pl.LazyFrame) -> pl.LazyFrame:
    """Add features to this quarter's target table.

    rows: this quarter's table from make_target.
    last: the previous quarter's table from make_target.
    Every feature is known at the end of the quarter, so nothing leaks.
    """
    # What happened to each position, and to each stock, last quarter
    last = last.select("CIK", "CUSIP", "stock_return", last_sold="fraction_sold")
    crowd = last.group_by("CUSIP").agg(
        crowd_sold=pl.col("last_sold").mean(),
        last_return=pl.col("stock_return").median(),
    )
    last = last.drop("stock_return")
    rows = rows.join(last, on=["CIK", "CUSIP"], how="left")
    rows = rows.join(crowd, on="CUSIP", how="left")
    # No record last quarter means a new position (or a manager who did not file)
    rows = rows.with_columns(is_new=pl.col("last_sold").is_null())

    # Size of the position, of the manager's portfolio, and how popular the stock is
    value = pl.col("VALUE")
    rows = rows.with_columns(
        # A manager whose positions all have value 0 gets weight 0, not NaN
        weight=(value / value.sum().over("CIK")).fill_nan(0),
        value=value,
        positions=pl.len().over("CIK"),
        portfolio_value=value.sum().over("CIK"),
        holders=pl.len().over("CUSIP"),
    )

    # Keep the identifiers, the features and the target
    return rows.select(
        "CIK",
        "CUSIP",
        "PERIODOFREPORT",
        "weight",
        "value",
        "positions",
        "portfolio_value",
        "holders",
        "last_sold",
        "crowd_sold",
        "last_return",
        "is_new",
        "IS_AMENDED",
        "FILINGMANAGER_STATEORCOUNTRY",
        "INVESTMENTDISCRETION",
        "fraction_sold",
    )


def add_market(rows: pl.LazyFrame) -> pl.LazyFrame:
    """Add market data for each quarter, downloaded free from FRED (no login).

    market_return: Nasdaq Composite return over the quarter.
    vix, vix_change: volatility index at quarter end and its change.
    yield_10y: 10-year US Treasury yield at quarter end.
    """
    url = "https://fred.stlouisfed.org/graph/fredgraph.csv?id="
    series = {"nasdaq": "NASDAQCOM", "vix": "VIXCLS", "yield_10y": "DGS10"}
    quarters = rows.select("PERIODOFREPORT").unique().sort("PERIODOFREPORT")
    # Last day of the previous quarter
    previous = pl.col("PERIODOFREPORT").dt.offset_by("-3mo").dt.month_end()
    quarters = quarters.with_columns(PREVIOUS=previous)
    for name, code in series.items():
        text = urllib.request.urlopen(url + code, timeout=60).read()
        days = pl.read_csv(io.BytesIO(text), null_values=["."], try_parse_dates=True)
        days = days.drop_nulls().sort("observation_date").lazy()
        days = days.rename({"observation_date": "DAY", code: name})
        # Last value on or before the quarter end, and on or before the previous one
        quarters = quarters.join_asof(
            days, left_on="PERIODOFREPORT", right_on="DAY"
        ).drop("DAY")
        old = days.rename({"DAY": "OLD_DAY", name: "previous_" + name})
        quarters = quarters.join_asof(old, left_on="PREVIOUS", right_on="OLD_DAY").drop(
            "OLD_DAY"
        )
    quarters = quarters.select(
        "PERIODOFREPORT",
        market_return=pl.col("nasdaq") / pl.col("previous_nasdaq") - 1,
        vix=pl.col("vix"),
        vix_change=pl.col("vix") - pl.col("previous_vix"),
        yield_10y=pl.col("yield_10y"),
    )
    return rows.join(quarters, on="PERIODOFREPORT", how="left")


def build_dataset(amended: pl.LazyFrame, quarters: pl.Series, path: Path) -> None:
    """Build the target and features for all quarters and save them to one parquet file.

    Each quarter is written to its own file first, so memory use stays small.
    """
    folder = path.parent / "quarters"
    folder.mkdir(parents=True, exist_ok=True)
    last_target = None
    previous = clean_quarter(amended, quarters[0])
    for quarter in quarters[1:]:
        current = clean_quarter(amended, quarter)
        target = make_target(
            previous, current, find_splits(previous, current)
        ).collect()
        if last_target is not None:
            rows = add_features(target.lazy(), last_target.lazy())
            rows.collect().write_parquet(folder / f"{quarter}.parquet")
        last_target, previous = target, current
    add_market(pl.scan_parquet(folder / "*.parquet")).sink_parquet(path)


# Build the prepared dataset: pixi run prepare
if __name__ == "__main__":
    amended = apply_amendments(clean_filings())
    quarters = amended.select("PERIODOFREPORT").unique().collect().to_series().sort()
    path = PROJECT_ROOT / load_config()["paths"]["prepared"]
    build_dataset(amended, quarters, path)
    print("saved", path)
