"""Typed view of config/tutor.yaml."""

from __future__ import annotations

from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from core.config import load_yaml


class CompilerConfig(BaseModel):
    """Counts the lesson compiler's code checks hold the LLM drafts to (T6)."""

    model_config = ConfigDict(extra="forbid")

    check_aliases_min: int = Field(ge=0)
    check_aliases_max: int = Field(ge=1)
    alternative_frames_max: int = Field(ge=0)
    key_terms_max: int = Field(ge=1)


class SequencerConfig(BaseModel):
    """The case sequencer and multi-session simulations (T7, Q35, Q38, Q41)."""

    model_config = ConfigDict(extra="forbid")

    course: str  # default course file: the lessons `tutor next` chooses from (Q35 a)
    remedial_per_missed_turning_point: int = Field(ge=0)  # Q38 a: at most this many remedial cases each
    sim_max_sessions: int = Field(ge=1)  # a simulated learner stops after this many sessions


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
    request_group_threshold: float = Field(gt=0, le=1)  # P4
    probes_before_hint: int = Field(ge=1)
    turns_before_ladder: int = Field(ge=1)
    raw_turns_in_memory: int = Field(ge=0)
    validation_retries: int = Field(ge=0)
    summarize_every_n_turns: int = Field(ge=1)
    summarize_on_frame_change: bool = False  # U1
    summary_max_words: int = Field(ge=50)
    leak_threshold: float = Field(gt=0, le=1)
    leak_llm_judge: bool
    assessment_turns_per_stage: int = Field(ge=1)
    sim_max_turns: int = Field(ge=1)
    sim_runs_per_persona: int = Field(ge=1)
    compiler: CompilerConfig
    fading_window_sessions: int = Field(ge=1)
    fading_majority: float = Field(ge=0, lt=1)
    sequencer: SequencerConfig


def load_tutor_config(path: str | Path = "tutor.yaml") -> TutorConfig:
    return TutorConfig.model_validate(load_yaml(path))
