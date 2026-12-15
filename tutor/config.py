"""Typed view of config/tutor.yaml."""

from __future__ import annotations

from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field

from core.config import load_yaml


class TutorConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    capture_db: str
    tutor_db: str
    lessons_dir: str
    request_match_threshold: float = Field(gt=0, le=1)
    menu_margin: float = Field(ge=0, lt=1)
    menu_max_items: int = Field(ge=2)
    probes_before_hint: int = Field(ge=1)
    turns_before_ladder: int = Field(ge=1)
    raw_turns_in_memory: int = Field(ge=0)


def load_tutor_config(path: str | Path = "tutor.yaml") -> TutorConfig:
    return TutorConfig.model_validate(load_yaml(path))
