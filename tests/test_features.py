import polars as pl
import pytest

from sell_forecast.features import make_target


@pytest.mark.parametrize(
    "shares_next, factor, expected",
    [
        (100, 1, 0.0),  # kept everything
        (25, 1, 0.75),  # sold three quarters
        (150, 1, 0.0),  # bought more, so nothing sold
        (200, 4, 0.5),  # 4-for-1 split, then sold half
    ],
)
def test_fraction_sold(shares_next: float, factor: float, expected: float) -> None:
    columns = {"CIK": ["1"], "CUSIP": ["ABC"], "VALUE": [10.0], "PRICE_ODD": [False]}
    now = pl.LazyFrame({**columns, "SSHPRNAMT": [100.0]})
    after = pl.LazyFrame({**columns, "SSHPRNAMT": [float(shares_next)]})
    splits = pl.LazyFrame({"CUSIP": ["ABC"], "FACTOR": [float(factor)]})
    result = make_target(now, after, splits).collect()
    assert result["fraction_sold"][0] == pytest.approx(expected)
