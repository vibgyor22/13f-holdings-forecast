import numpy as np
from sklearn.base import BaseEstimator, OneToOneFeatureMixin, TransformerMixin


class SignedLog(OneToOneFeatureMixin, TransformerMixin, BaseEstimator):
    """Replace each value x by sign(x) * log(1 + |x|)."""

    def fit(self, X, y=None):
        self.n_features_in_ = X.shape[1]
        return self

    def transform(self, X):
        X = np.asarray(X, dtype=float)
        return np.sign(X) * np.log1p(np.abs(X))
