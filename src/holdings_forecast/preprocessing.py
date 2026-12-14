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
