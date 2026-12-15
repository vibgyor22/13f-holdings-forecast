"""Add model features to the target table."""

import polars as pl


def add_features(rows: pl.LazyFrame, last: pl.LazyFrame) -> pl.LazyFrame:
    """Add features to this quarter's target table.

    rows: this quarter's table from make_target.
    last: the previous quarter's table from make_target.
    Every feature is known at the end of the quarter, so nothing leaks.
    """
    # What happened to each position, and to each stock, last quarter
    last = last.select("CIK", "CUSIP", last_sold="fraction_sold")
    crowd = last.group_by("CUSIP").agg(crowd_sold=pl.col("last_sold").mean())
    rows = rows.join(last, on=["CIK", "CUSIP"], how="left")
    rows = rows.join(crowd, on="CUSIP", how="left")
    # No record last quarter means a new position (or a manager who did not file)
    rows = rows.with_columns(is_new=pl.col("last_sold").is_null())

    # Size of the position, of the manager's portfolio, and how popular the stock is
    value = pl.col("VALUE")
    rows = rows.with_columns(
        # A manager whose positions all have value 0 gets weight 0, not NaN
        weight=(value / value.sum().over("CIK")).fill_nan(0),
        log_value=value.log1p(),
        positions=pl.len().over("CIK"),
        log_portfolio=value.sum().over("CIK").log1p(),
        holders=pl.len().over("CUSIP"),
    )

    # Keep the identifiers, the features and the target
    return rows.select(
        "CIK",
        "CUSIP",
        "PERIODOFREPORT",
        "weight",
        "log_value",
        "positions",
        "log_portfolio",
        "holders",
        "last_sold",
        "crowd_sold",
        "is_new",
        "PRICE_ODD",
        "IS_AMENDED",
        "FILINGMANAGER_STATEORCOUNTRY",
        "INVESTMENTDISCRETION",
        "fraction_sold",
    )
