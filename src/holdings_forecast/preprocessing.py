"""Clean the raw 13F tables."""

from datetime import date

import polars as pl

from holdings_forecast.config import load_config
from holdings_forecast.data import load_data


def clean_filings() -> pl.LazyFrame:
    """Keep holdings reports from the first quarter onwards."""
    submission = load_data("SUBMISSION")
    coverpage = load_data("COVERPAGE")
    filings = submission.join(coverpage, on="ACCESSION_NUMBER")
    # Some manager IDs lack leading zeros, so pad them all to 10 digits
    filings = filings.with_columns(pl.col("CIK").str.zfill(10))
    filings = filings.filter(pl.col("REPORTTYPE") != "13F NOTICE")
    first = load_config()["window"]["first_period"]
    filings = filings.filter(pl.col("PERIODOFREPORT") >= first)
    return filings


def apply_amendments(filings: pl.LazyFrame) -> pl.LazyFrame:
    """Keep the latest full report per manager and quarter, plus add-ons."""
    is_addon = pl.col("AMENDMENTTYPE").eq_missing("NEW HOLDINGS")
    addons = filings.filter(is_addon)
    full = filings.filter(~is_addon)
    full = full.sort("FILING_DATE", "AMENDMENTTYPE", "ACCESSION_NUMBER")
    latest = full.unique(
        subset=["CIK", "PERIODOFREPORT"], keep="last", maintain_order=True
    )
    return pl.concat([latest, addons])


def clean_holdings(filings: pl.LazyFrame) -> pl.LazyFrame:
    """Keep share holdings from the good filings."""
    holdings = load_data("INFOTABLE")
    holdings = holdings.filter(pl.col("SSHPRNAMTTYPE") == "SH")
    holdings = holdings.filter(pl.col("PUTCALL").is_null())
    holdings = holdings.filter(pl.col("SSHPRNAMT") > 0)
    return holdings.join(filings, on="ACCESSION_NUMBER")


def sum_duplicates(holdings: pl.LazyFrame) -> pl.LazyFrame:
    """Make one row per manager, quarter and stock."""
    holdings = holdings.with_columns(pl.col("CUSIP").str.to_uppercase())
    groups = holdings.group_by("CIK", "PERIODOFREPORT", "CUSIP")
    return groups.agg(
        pl.col("SSHPRNAMT", "VALUE", "VOTING_AUTH_SOLE").sum(),
        pl.col("NAMEOFISSUER", "TITLEOFCLASS", "INVESTMENTDISCRETION").min(),
        pl.col("FILING_DATE", "FILINGMANAGER_STATEORCOUNTRY").min(),
        (pl.col("ISAMENDMENT") == "Y").any().alias("IS_AMENDED"),
    )


def fix_units(holdings: pl.LazyFrame) -> pl.LazyFrame:
    """Put VALUE in dollars and flag rows with odd prices."""
    value = pl.col("VALUE")
    price = pl.when(value > 0).then(value / pl.col("SSHPRNAMT"))
    ratio = price / price.median().over("CUSIP", "PERIODOFREPORT")

    # Filings before 3 January 2023 are in thousands
    old = pl.col("FILING_DATE") < date(2023, 1, 3)
    holdings = holdings.with_columns(
        VALUE=pl.when(old).then(value * 1000).otherwise(value)
    )

    # Some managers used the wrong units: rescale their whole filing
    holdings = holdings.with_columns(RATIO=ratio)
    typical = pl.col("RATIO").median().over("CIK", "PERIODOFREPORT")
    fixed = (
        pl.when(typical < 0.01)
        .then(value * 1000)
        .when(typical > 100)
        .then(value / 1000)
        .otherwise(value)
    )
    holdings = holdings.with_columns(VALUE=fixed)

    # Flag rows more than 1.5 times above or below the stock's median
    odd = ~ratio.is_between(1 / 1.5, 1.5)
    return holdings.with_columns(PRICE_ODD=odd.fill_null(True)).drop("RATIO")


def find_splits(now: pl.LazyFrame, after: pl.LazyFrame) -> pl.LazyFrame:
    """Find stocks that split between two quarters, and by how much."""
    # Each manager's stock in both quarters, leaving out odd prices
    both = now.join(after, on=["CIK", "CUSIP"], suffix="_NEXT")
    both = both.filter(~pl.col("PRICE_ODD"), ~pl.col("PRICE_ODD_NEXT"))

    # How many times did shares and price change for each manager?
    price_now = pl.col("VALUE") / pl.col("SSHPRNAMT")
    price_next = pl.col("VALUE_NEXT") / pl.col("SSHPRNAMT_NEXT")
    both = both.with_columns(
        SHARES=pl.col("SSHPRNAMT_NEXT") / pl.col("SSHPRNAMT"),
        PRICE=price_next / price_now,
    )

    # One line per stock: the typical change, and how many managers agree
    typical = pl.col("SHARES").median()
    stocks = both.group_by("CUSIP").agg(
        HOLDERS=pl.len(),
        SHARES=typical,
        PRICE=pl.col("PRICE").median(),
        AGREE=((pl.col("SHARES") / typical - 1).abs() < 0.25).mean(),
    )

    # A split: shares changed a lot, price moved the opposite way, most agree
    splits = stocks.filter(
        pl.col("HOLDERS") >= 20,
        (pl.col("SHARES") > 1.4) | (pl.col("SHARES") < 0.7),
        (pl.col("SHARES") * pl.col("PRICE")).is_between(0.5, 2),
        pl.col("AGREE") >= 0.6,
    )

    # Round to a tidy factor: 4 means 4-for-1, 0.125 means 1-for-8
    up = (pl.col("SHARES") * 2).round() / 2
    down = 2 / (2 / pl.col("SHARES")).round()
    factor = pl.when(pl.col("SHARES") > 1).then(up).otherwise(down)
    return splits.select("CUSIP", FACTOR=factor)


def clean_quarter(amended: pl.LazyFrame, day: date) -> pl.LazyFrame:
    """Clean the holdings of one quarter (steps 4 to 6) and keep the result in memory."""
    quarter = amended.filter(pl.col("PERIODOFREPORT") == day)
    return fix_units(sum_duplicates(clean_holdings(quarter))).collect().lazy()


def all_splits(amended: pl.LazyFrame, quarters: list[date]) -> pl.DataFrame:
    """Stock splits found between every pair of quarters."""
    found = []
    previous = clean_quarter(amended, quarters[0])
    for quarter in quarters[1:]:
        current = clean_quarter(amended, quarter)
        splits = find_splits(previous, current).collect()
        found.append(splits.with_columns(QUARTER=pl.lit(quarter)))
        previous = current
    return pl.concat(found)
