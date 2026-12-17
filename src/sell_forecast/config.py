"""Project paths and settings."""

from pathlib import Path
from typing import Any

import yaml

PROJECT_ROOT = Path(__file__).resolve().parents[2]


def load_config() -> dict[str, Any]:
    """Return the settings in config.yaml as a dictionary."""

    with open(PROJECT_ROOT / "config.yaml", encoding="utf-8") as file:
        return yaml.safe_load(file)
