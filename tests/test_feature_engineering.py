import numpy as np

from holdings_forecast.feature_engineering import SignedLog


def test_signed_log():
    result = SignedLog().fit_transform(np.array([[0.0]]))
    assert result[0, 0] == 0.0
