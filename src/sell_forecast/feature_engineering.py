"""Custom scikit-learn transformers."""

import numpy as np
from numpy.typing import ArrayLike
from sklearn.base import BaseEstimator, OneToOneFeatureMixin, TransformerMixin


class SignedLog(OneToOneFeatureMixin, TransformerMixin, BaseEstimator):
    """Replace each value x by sign(x) * log(1 + |x|)."""

    def fit(self, X: ArrayLike, y: ArrayLike | None = None) -> "SignedLog":
        """Record the number of columns; nothing else is learned."""
        self.n_features_in_ = np.shape(X)[1]
        return self

    def transform(self, X: ArrayLike) -> np.ndarray:
        """Apply the signed log to every value."""
        X = np.asarray(X, dtype=float)
        return np.sign(X) * np.log1p(np.abs(X))
