"""Evaluate the tuned GLM and LGBM models on the test managers."""

import dalex as dx
import joblib
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import polars as pl
from scipy.special import xlogy
from sklearn.metrics import roc_auc_score
from sklearn.model_selection import train_test_split

from sell_forecast.config import PROJECT_ROOT, load_config

FIGURES = PROJECT_ROOT / "figures"
FIGURES.mkdir(exist_ok=True)

# 1. The same train and test split as in model_training
config = load_config()
seed = config["model"]["random_state"]
data = pl.scan_parquet(PROJECT_ROOT / config["paths"]["prepared"])
managers = data.select("CIK").unique().sort("CIK").collect()["CIK"].to_list()
train_ids, test_ids = train_test_split(
    managers, test_size=config["model"]["test_size"], random_state=seed
)

# 2. Load the saved models and the test managers
models = {
    "GLM": joblib.load(PROJECT_ROOT / "data" / "glm.joblib"),
    "LGBM": joblib.load(PROJECT_ROOT / "data" / "lgbm.joblib"),
}
features = list(models["GLM"].feature_names_in_)
test = data.filter(pl.col("CIK").is_in(test_ids))
test = test.select(["fraction_sold", *features]).collect().to_pandas()
X, y = test[features], test["fraction_sold"].to_numpy()
# dalex needs decimal (not whole-number) columns for partial dependence
X = X.astype({column: "float64" for column in X.select_dtypes("number")})
print("test rows:", len(test))


def gini(actual, ranking):
    """Gini coefficient of the actual values when sorted by the ranking."""
    cumulative = np.cumsum(actual[np.argsort(ranking)]) / actual.sum()
    return 1 - 2 * cumulative.mean()


# 3. Error measures, with "always predict the training average" as a baseline
train_mean = (
    data.filter(pl.col("CIK").is_in(train_ids))
    .select(pl.col("fraction_sold").mean())
    .collect()
    .item()
)
predictions = {name: model.predict(X) for name, model in models.items()}
predictions = {"Baseline": np.full(len(y), train_mean), **predictions}

scores = {}
for name, pred in predictions.items():
    scores[name] = {
        "MSE": np.mean((y - pred) ** 2),
        "MAE": np.mean(np.abs(y - pred)),
        # Binomial deviance: 0 means every fraction is predicted exactly
        "deviance": 2
        * np.mean(xlogy(y, y / pred) + xlogy(1 - y, (1 - y) / (1 - pred))),
        # How well the rows are ranked: 1 is perfect, 0 is random.
        # The baseline gives every row the same value, so it cannot rank.
        "normalized gini": 0 if name == "Baseline" else gini(y, pred) / gini(y, y),
        # AUC: 1 is perfect, 0.5 is random
        "exit AUC": roc_auc_score(y == 1, pred),
        "any sale AUC": roc_auc_score(y > 0, pred),
        "mean predicted": pred.mean(),
        "mean actual": y.mean(),
    }
print(pd.DataFrame(scores).T.round(4).to_string())

# 4. Predicted vs actual: average both within 10 equal-sized prediction groups
plt.figure(figsize=(6, 6))
for name in models:
    groups = pd.qcut(predictions[name], 10, labels=False, duplicates="drop")
    means = (
        pd.DataFrame({"pred": predictions[name], "actual": y}).groupby(groups).mean()
    )
    plt.plot(means["pred"], means["actual"], marker="o", label=name)
plt.axline((0, 0), slope=1, color="grey", linestyle="--", label="perfect")
plt.xlabel("mean predicted fraction sold")
plt.ylabel("mean actual fraction sold")
plt.legend()
plt.savefig(FIGURES / "predicted_vs_actual.png", dpi=200, bbox_inches="tight")
plt.close()

# 5. Feature importance: how much the error grows when a feature is shuffled
explainers = {
    name: dx.Explainer(model, X, y, label=name, verbose=False)
    for name, model in models.items()
}
top = {}
figure, axes = plt.subplots(1, 2, figsize=(12, 6))
for axis, (name, explainer) in zip(axes, explainers.items()):
    result = explainer.model_parts(random_state=seed).result
    loss = result.set_index("variable")["dropout_loss"]
    importance = loss.drop(["_full_model_", "_baseline_"]) - loss["_full_model_"]
    importance = importance.sort_values()
    axis.barh(importance.index, importance.values)
    axis.set_title(name)
    axis.set_xlabel("increase in RMSE")
    top[name] = importance.index[::-1][:5].tolist()
    print(name, "top 5:", top[name])
figure.tight_layout()
figure.savefig(FIGURES / "feature_importance.png", dpi=200)
plt.close(figure)

# 6. Partial dependence of both models for the LGBM's top 5 features
figure, axes = plt.subplots(2, 3, figsize=(15, 8))
for axis, feature in zip(axes.flat, top["LGBM"]):
    kind = "numerical" if pd.api.types.is_numeric_dtype(X[feature]) else "categorical"
    for name, explainer in explainers.items():
        profile = explainer.model_profile(
            variables=[feature],
            variable_type=kind,
            random_state=seed,
            verbose=False,
        ).result
        # Categories are points only, as there is no order to join them in
        style = "-" if kind == "numerical" else "."
        axis.plot(profile["_x_"], profile["_yhat_"], style, label=name)
    axis.set_title(feature)
    # Very skewed features are easier to read on a log-like scale
    if feature in ["value", "portfolio_value", "positions", "holders"]:
        axis.set_xscale("symlog")
    if kind == "categorical":
        axis.tick_params(axis="x", labelrotation=90, labelsize=5)
axes.flat[0].set_ylabel("predicted fraction sold")
axes.flat[0].legend()
axes.flat[-1].axis("off")
figure.tight_layout()
figure.savefig(FIGURES / "partial_dependence.png", dpi=200)
plt.close(figure)
print("figures saved in", FIGURES)
