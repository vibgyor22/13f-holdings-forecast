"""Clean the raw 13F tables."""

import polars as pl

from holdings_forecast.config import load_config
from holdings_forecast.data import load_data


def clean_filings() -> pl.LazyFrame:
    """Keep holdings reports from the first quarter onwards."""
    submission = load_data("SUBMISSION")
    coverpage = load_data("COVERPAGE")
    filings = submission.join(coverpage, on="ACCESSION_NUMBER")
    filings = filings.filter(pl.col("REPORTTYPE") != "13F NOTICE")
    first = load_config()["window"]["first_period"]
    filings = filings.filter(pl.col("PERIODOFREPORT") >= first)
    return filings


def apply_amendments(filings: pl.LazyFrame) -> pl.LazyFrame:
    """Keep the latest full report per manager and quarter, plus add-ons."""
    is_addon = pl.col("AMENDMENTTYPE").eq_missing("NEW HOLDINGS")
    addons = filings.filter(is_addon)
    full = filings.filter(~is_addon)
    full = full.sort("FILING_DATE", "AMENDMENTTYPE")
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
    groups = holdings.group_by("CIK", "PERIODOFREPORT", "CUSIP")
    return groups.agg(
        pl.col("SSHPRNAMT", "VALUE", "VOTING_AUTH_SOLE").sum(),
        pl.col("NAMEOFISSUER", "TITLEOFCLASS", "INVESTMENTDISCRETION").min(),
        pl.col("FILING_DATE", "FILINGMANAGER_STATEORCOUNTRY").min(),
        (pl.col("ISAMENDMENT") == "Y").any().alias("IS_AMENDED"),
    )
