"""Config loading shared by both halves.

Each half defines its own Pydantic config model (capture/config.py,
tutor/config.py); this module only finds and reads the YAML files.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml
from dotenv import load_dotenv

REPO_ROOT = Path(__file__).resolve().parent.parent
CONFIG_DIR = REPO_ROOT / "config"


def load_env() -> None:
    """Load `.env` from the repo root into the environment (keys stay out of code and logs)."""
    load_dotenv(REPO_ROOT / ".env", override=False)


def load_yaml(name_or_path: str | Path) -> dict[str, Any]:
    """Read a YAML file. A bare name like "capture.yaml" is looked up in config/."""
    path = Path(name_or_path)
    if not path.is_absolute() and not path.exists():
        path = CONFIG_DIR / path
    with path.open(encoding="utf-8") as fh:
        data = yaml.safe_load(fh) or {}
    if not isinstance(data, dict):
        raise ValueError(f"{path} must contain a YAML mapping at the top level")
    return data


def resolve_path(path: str | Path) -> Path:
    """Resolve a path from config relative to the repo root."""
    p = Path(path)
    return p if p.is_absolute() else REPO_ROOT / p
