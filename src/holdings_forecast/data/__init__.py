"""Load the SEC Form 13F data sets."""

import zipfile
from pathlib import Path

import polars as pl

from holdings_forecast.config import PROJECT_ROOT, load_config

COLUMNS = {
    "SUBMISSION": [
        "ACCESSION_NUMBER",
        "FILING_DATE",
        "SUBMISSIONTYPE",
        "CIK",
        "PERIODOFREPORT",
    ],
    "COVERPAGE": [
        "ACCESSION_NUMBER",
        "ISAMENDMENT",
        "AMENDMENTTYPE",
        "REPORTTYPE",
        "FILINGMANAGER_STATEORCOUNTRY",
    ],
    "INFOTABLE": [
        "ACCESSION_NUMBER",
        "NAMEOFISSUER",
        "TITLEOFCLASS",
        "CUSIP",
        "VALUE",
        "SSHPRNAMT",
        "SSHPRNAMTTYPE",
        "PUTCALL",
        "INVESTMENTDISCRETION",
        "VOTING_AUTH_SOLE",
        "VOTING_AUTH_SHARED",
        "VOTING_AUTH_NONE",
    ],
}
DATES = ["FILING_DATE", "PERIODOFREPORT"]
NUMBERS = [
    "VALUE",
    "SSHPRNAMT",
    "VOTING_AUTH_SOLE",
    "VOTING_AUTH_SHARED",
    "VOTING_AUTH_NONE",
]


def list_zips() -> list[Path]:
    """Return the downloaded zip files, sorted by name."""
    folder = PROJECT_ROOT / load_config()["paths"]["zips"]
    return sorted(folder.glob("*.zip"))


def read_table(zip_path: Path, table: str) -> pl.DataFrame:
    """Read the columns we need from one table in a zip, as text."""
    with zipfile.ZipFile(zip_path) as archive:
        name = next(n for n in archive.namelist() if n.endswith(f"{table}.tsv"))
        return pl.read_csv(
            archive.read(name),
            separator="\t",
            quote_char=None,
            infer_schema=False,
            columns=COLUMNS[table],
        )


def save_table(zip_path: Path, table: str) -> Path:
    """Save one table from one zip as parquet, with dates and numbers typed."""
    parquet = PROJECT_ROOT / load_config()["paths"]["parquet"]
    target = parquet / table.lower() / f"{zip_path.stem}.parquet"
    target.parent.mkdir(parents=True, exist_ok=True)
    frame = read_table(zip_path, table)
    dates = [c for c in DATES if c in frame.columns]
    numbers = [c for c in NUMBERS if c in frame.columns]
    frame = frame.with_columns(
        pl.col(dates).str.to_date("%d-%b-%Y"),
        pl.col(numbers).cast(pl.Float64),
    )
    frame.write_parquet(target)
    return target


def load_data(table: str) -> pl.LazyFrame:
    """Return one raw table from all zips, converting any not yet saved."""
    parquet = PROJECT_ROOT / load_config()["paths"]["parquet"]
    files = []
    for zip_path in list_zips():
        target = parquet / table.lower() / f"{zip_path.stem}.parquet"
        if not target.exists():
            save_table(zip_path, table)
        files.append(target)
    return pl.scan_parquet(files)
