import numpy as np
import pytest

from sell_forecast.feature_engineering import SignedLog


@pytest.mark.parametrize(
    "value, expected",
    [(0, 0), (1, np.log(2)), (99, np.log(100)), (-99, -np.log(100))],
)
def test_signed_log(value: float, expected: float) -> None:
    result = SignedLog().fit_transform(np.array([[value]]))
    assert result[0, 0] == pytest.approx(expected)
