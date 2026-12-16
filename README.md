# 13F sell forecast

Predicts the fraction of each stock position that a US institutional investment
manager sells in the next quarter, using SEC Form 13F filings.

## Installation

Install [Pixi](https://pixi.sh), then run from the project folder:

```
pixi install
pixi run pre-commit install
```

## Data

The raw data is free and needs no account. Download the 54 SEC zip files
(about 2.7 GB) with:

```
pixi run download
```

It asks for your name and email, because the SEC requires automated downloads to
identify themselves. They are sent only to the SEC and are not saved. Files you
already have are skipped.

If the download fails, get the files by hand instead:

1. Open the SEC [Form 13F Data Sets](https://www.sec.gov/data-research/sec-markets-data/form-13f-data-sets) page.
2. Download these 54 zip files: every quarterly file from `2013q2_form13f.zip` to
   `2023q4_form13f.zip` (43 files), and every later file up to `01jun2026-31aug2026_form13f.zip` (11 files).
3. Put them, still zipped, in `data/raw/zips/`.

Market data is downloaded automatically from FRED while the dataset is built.

## Running

Run these in order from the project folder:

```
pixi run prepare
pixi run train
pixi run evaluate
pixi run figures
pixi run pytest
```

| Step | Output |
|---|---|
| Prepare | `data/prepared.parquet` |
| Training | `data/glm.joblib`, `data/lgbm.joblib` |
| Evaluation | Scores in the terminal, plots in `figures/` |
| Figures | Data plots for the report in `figures/` |

`notebooks/eda_cleaning.ipynb` shows the exploration and the reasons for each
cleaning step. It is saved with its outputs, so it does not need to be run.

## Subsample tuning

The prepared dataset has 71,974,369 rows from 12,711 managers, split by manager:

| Data | Managers | Rows |
|---|---|---|
| Training | 10,168 | 57,647,382 |
| Grid search (random sample of the training managers) | 1,000 | 5,525,459 |
| Test | 2,543 | 14,326,987 |

Hyperparameters are tuned on a subsample (subsample tuning): the grid search
uses only the 1,000-manager sample, because tuning on all training
managers overloaded the laptop used for this project (several hours and most of
its 32 GB of memory). The best settings are then used to train each final model
once on all training rows. The models are evaluated on all test rows.

`pixi run train` saves the grid search results in `data/*_search.joblib`. If
these files exist, tuning is skipped and the saved settings are used. They are
not in the repository, so the first run does the full grid search. Delete them
to tune again.

## Disk space and running time

Keep about 15 GB of disk space free: the data files take about 9 GB, plus the
Pixi environment. The project was run on a Windows laptop with 32 GB of memory.

| Command | Approximate time |
|---|---|
| `pixi run download` | 2.9 GB, depends on the connection |
| `pixi run prepare` | 10 minutes |
| `pixi run train` | 1 hour |
| `pixi run evaluate` | 15 minutes |

## AI use statement

In accordance with the D100/D400 assessment guidelines, Anthropic's Claude was used as a supplementary reference and editorial aid—comparable to official library documentation or Stack Overflow—and not to generate substantial parts of the codebase or the written report. Specifically, Claude was utilized up to the permitted scope for:

* **Debugging & Environment Troubleshooting:** Interpreting stack traces, resolving package dependency conflicts (e.g., Pixi/Conda configuration), and troubleshooting pre-commit hook setups.
* **API & Syntax Reference:** Looking up function signatures, parameter options, and boilerplate syntax for libraries used in the pipeline (`polars` lazy execution, `glum`, `lightgbm`, `dalex`, `scikit-learn`, `pytest`, and `matplotlib`).
* **Code Refactoring & Documentation Formatting:** Checking type hint conventions, docstring formatting, and minor syntax cleanups on author-written functions.
* **Report Proofreading & Conciseness:** Proofreading author-drafted text for grammar, spelling, academic tone, and clarity, as well as trimming phrasing to meet the 2,500-word limit.
* **Report Formatting & Layout:** Structuring tables and notation in Microsoft Word based on numbers already computed by the repository code.

All dataset selection, exploratory data analysis, SEC 13F and FRED data cleaning logic (including stock-split detection and unit rescaling), custom scikit-learn transformers, unit tests, modelling pipelines, subsample hyperparameter tuning, and analytical interpretations were designed, written, and verified independently by the author. Every number and figure in the report is reproduced directly by code committed in this repository.
