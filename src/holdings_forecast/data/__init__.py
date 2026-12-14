"""Load the SEC Form 13F data sets."""

import zipfile
from pathlib import Path

import polars as pl

from holdings_forecast.config import PROJECT_ROOT, load_config


def list_zips() -> list[Path]:
    """Return the downloaded zip files, sorted by name."""
    folder = PROJECT_ROOT / load_config()["paths"]["zips"]
    return sorted(folder.glob("*.zip"))


def read_table(zip_path: Path, table: str) -> pl.DataFrame:
    """Read one table from a zip file, keeping every column as text."""
    with zipfile.ZipFile(zip_path) as archive:
        name = next(n for n in archive.namelist() if n.endswith(f"{table}.tsv"))
        return pl.read_csv(
            archive.read(name),
            separator="\t",
            quote_char=None,
            infer_schema=False,
        )
