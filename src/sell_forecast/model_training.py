"""Tune and train the GLM and LGBM models."""

import joblib
import pandas as pd
import polars as pl
from glum import GeneralizedLinearRegressor
from lightgbm import LGBMRegressor
from sklearn.compose import ColumnTransformer
from sklearn.impute import SimpleImputer
from sklearn.model_selection import GridSearchCV, GroupKFold, train_test_split
from sklearn.pipeline import Pipeline, make_pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from sell_forecast.config import PROJECT_ROOT, load_config
from sell_forecast.feature_engineering import SignedLog

SKEWED = ["value", "portfolio_value", "positions", "holders", "last_return"]
NUMERIC = [
    "weight",
    "last_sold",
    "crowd_sold",
    "is_new",
    "IS_AMENDED",
    "market_return",
    "vix",
    "vix_change",
    "yield_10y",
]
CATEGORICAL = ["FILINGMANAGER_STATEORCOUNTRY", "INVESTMENTDISCRETION"]
FEATURES = SKEWED + NUMERIC + CATEGORICAL

# 1. Split the managers into train and test
config = load_config()
seed = config["model"]["random_state"]
data = pl.scan_parquet(PROJECT_ROOT / config["paths"]["prepared"])
managers = data.select("CIK").unique().sort("CIK").collect()["CIK"].to_list()
train_ids, test_ids = train_test_split(
    managers, test_size=config["model"]["test_size"], random_state=seed
)


def load_managers(ids: list[str]) -> pd.DataFrame:
    """Load the rows of the given managers, with only the columns the models use."""
    rows = data.filter(pl.col("CIK").is_in(ids))
    frame = rows.select(["CIK", "fraction_sold", *FEATURES]).collect().to_pandas()
    print("rows used:", len(frame))
    return frame


# 2. The two pipelines
glm = Pipeline(
    [
        (
            "preprocess",
            ColumnTransformer(
                [
                    (
                        "skewed",
                        make_pipeline(SignedLog(), SimpleImputer(), StandardScaler()),
                        SKEWED,
                    ),
                    (
                        "numeric",
                        make_pipeline(SimpleImputer(), StandardScaler()),
                        NUMERIC,
                    ),
                    (
                        "categorical",
                        OneHotEncoder(handle_unknown="ignore"),
                        CATEGORICAL,
                    ),
                ]
            ),
        ),
        ("model", GeneralizedLinearRegressor(family="binomial")),
    ]
)
lgbm = Pipeline(
    [
        (
            "preprocess",
            ColumnTransformer(
                [("categorical", OneHotEncoder(handle_unknown="ignore"), CATEGORICAL)],
                remainder="passthrough",
            ),
        ),
        (
            "model",
            LGBMRegressor(objective="cross_entropy", random_state=seed, verbose=-1),
        ),
    ]
)

# The settings tried for each model.
# A first grid (alpha up to 0.01; learning_rate 0.05 or 0.1; 100 or 300 trees;
# 31 or 63 leaves; min_child_weight 1 or 10) had its best values on the edges,
# so the grids were moved beyond them.
searches = {
    "glm": (
        glm,
        {"model__alpha": [0.001, 0.01, 0.1], "model__l1_ratio": [0, 0.5]},
    ),
    "lgbm": (
        lgbm,
        {
            "model__learning_rate": [0.025, 0.05],
            "model__n_estimators": [50, 100],
            "model__num_leaves": [15, 31],
            "model__min_child_weight": [10, 100],
        },
    ),
}

if __name__ == "__main__":
    # 3. Tune on 1,000 training managers with 5-fold cross-validation.
    # A saved search is reused; delete data/*_search.joblib to tune again.
    best_params = {}
    for name, (pipeline, grid) in searches.items():
        search_file = PROJECT_ROOT / "data" / f"{name}_search.joblib"
        if not search_file.exists():
            sample = load_managers(train_ids[:1000])
            search = GridSearchCV(
                pipeline,
                grid,
                cv=GroupKFold(5),
                scoring="neg_mean_squared_error",
                refit=False,
                verbose=3,
            )
            search.fit(sample[FEATURES], sample["fraction_sold"], groups=sample["CIK"])
            joblib.dump(search, search_file)
            del sample  # free the memory
        search = joblib.load(search_file)
        print(name, search.best_params_, -search.best_score_)
        best_params[name] = search.best_params_

    # 4. Train each model once on all training managers, with its best settings
    train = load_managers(train_ids)
    for name, (pipeline, _) in searches.items():
        print("training", name, "on all training managers")
        pipeline.set_params(**best_params[name])
        pipeline.fit(train[FEATURES], train["fraction_sold"])
        joblib.dump(pipeline, PROJECT_ROOT / "data" / f"{name}.joblib")
        print("saved", name)
