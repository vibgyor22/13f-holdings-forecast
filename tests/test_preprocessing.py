from datetime import date

import polars as pl
import pytest

from sell_forecast.preprocessing import apply_amendments, sum_duplicates


def test_apply_amendments_keeps_latest_report() -> None:
    filings = pl.LazyFrame(
        {
            "ACCESSION_NUMBER": ["original", "restatement", "addon"],
            "CIK": ["1", "1", "1"],
            "PERIODOFREPORT": [date(2020, 3, 31)] * 3,
            "FILING_DATE": [date(2020, 5, 1), date(2020, 6, 1), date(2020, 7, 1)],
            "AMENDMENTTYPE": [None, "RESTATEMENT", "NEW HOLDINGS"],
        }
    )
    kept = apply_amendments(filings).collect()["ACCESSION_NUMBER"]
    assert sorted(kept) == ["addon", "restatement"]


def test_sum_duplicates_gives_one_row_per_stock() -> None:
    holdings = pl.LazyFrame(
        {
            "CIK": ["1", "1"],
            "PERIODOFREPORT": [date(2020, 3, 31)] * 2,
            "CUSIP": ["abc", "ABC"],
            "SSHPRNAMT": [100.0, 50.0],
            "VALUE": [10.0, 5.0],
            "VOTING_AUTH_SOLE": [0.0, 0.0],
            "NAMEOFISSUER": ["X", "X"],
            "TITLEOFCLASS": ["COM", "COM"],
            "INVESTMENTDISCRETION": ["SOLE", "SOLE"],
            "FILING_DATE": [date(2020, 5, 1)] * 2,
            "FILINGMANAGER_STATEORCOUNTRY": ["NY", "NY"],
            "ISAMENDMENT": ["N", "N"],
        }
    )
    result = sum_duplicates(holdings).collect()
    assert result.height == 1
    assert result["SSHPRNAMT"][0] == pytest.approx(150)
