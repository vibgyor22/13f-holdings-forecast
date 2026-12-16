"""Load the SEC Form 13F data sets."""

import shutil
import urllib.request
import zipfile
from pathlib import Path

import polars as pl

from sell_forecast.config import PROJECT_ROOT, load_config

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

# The SEC files used in this project
URL = "https://www.sec.gov/files/{}/data/form-13f-data-sets/{}_form13f.zip"
QUARTERS = [f"{year}q{q}" for year in range(2013, 2024) for q in range(1, 5)]
PERIODS = [
    "01jan2024-29feb2024",
    "01mar2024-31may2024",
    "01jun2024-31aug2024",
    "01sep2024-30nov2024",
    "01dec2024-28feb2025",
    "01mar2025-31may2025",
    "01jun2025-31aug2025",
    "01sep2025-30nov2025",
    "01dec2025-28feb2026",
    "01mar2026-31may2026",
    "01jun2026-31aug2026",
]
# The data starts in the second quarter of 2013, so the first quarter is left out
FILES = QUARTERS[1:] + PERIODS


def download_data(contact: str) -> None:
    """Download the SEC zip files that are not already saved.

    contact: your name and email, which the SEC asks automated downloads to send.
    """
    folder = PROJECT_ROOT / load_config()["paths"]["zips"]
    folder.mkdir(parents=True, exist_ok=True)
    for name in FILES:
        target = folder / f"{name}_form13f.zip"
        if target.exists():
            continue
        # The newest file sits in a different folder on the SEC website
        section = "structureddata"
        if name == "01jun2026-31aug2026":
            section = "datastandardsinnovation"
        request = urllib.request.Request(
            URL.format(section, name), headers={"User-Agent": contact}
        )
        print("downloading", target.name)
        # Save under a temporary name, so a broken download is never used
        part = target.with_suffix(".part")
        with (
            urllib.request.urlopen(request, timeout=300) as response,
            open(part, "wb") as file,
        ):
            shutil.copyfileobj(response, file)
        part.replace(target)


def list_zips() -> list[Path]:
    """Return the downloaded zip files, sorted by name."""
    folder = PROJECT_ROOT / load_config()["paths"]["zips"]
    zips = sorted(folder.glob("*.zip"))
    if not zips:
        raise FileNotFoundError(f"No zip files in {folder}. Run: pixi run download")
    return zips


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
