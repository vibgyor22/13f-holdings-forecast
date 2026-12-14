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
