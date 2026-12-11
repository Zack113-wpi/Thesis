"""Typed view of config/tutor.yaml."""

from __future__ import annotations

from pathlib import Path

from pydantic import BaseModel, ConfigDict

from core.config import load_yaml


class TutorConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    capture_db: str
    tutor_db: str
    lessons_dir: str


def load_tutor_config(path: str | Path = "tutor.yaml") -> TutorConfig:
    return TutorConfig.model_validate(load_yaml(path))
