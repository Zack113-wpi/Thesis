"""Typed view of config/tutor.yaml."""

from __future__ import annotations

from pathlib import Path
from typing import Literal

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
    request_matcher: Literal["llm", "embedding"]
    request_matcher_candidates: int = Field(ge=1)
    probes_before_hint: int = Field(ge=1)
    turns_before_ladder: int = Field(ge=1)
    raw_turns_in_memory: int = Field(ge=0)
    validation_retries: int = Field(ge=0)
    summarize_every_n_turns: int = Field(ge=1)
    summary_max_words: int = Field(ge=50)
    leak_threshold: float = Field(gt=0, le=1)
    leak_llm_judge: bool
    assessment_turns_per_stage: int = Field(ge=1)
    sim_max_turns: int = Field(ge=1)
    sim_runs_per_persona: int = Field(ge=1)


def load_tutor_config(path: str | Path = "tutor.yaml") -> TutorConfig:
    return TutorConfig.model_validate(load_yaml(path))
