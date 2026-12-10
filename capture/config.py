"""Typed view of config/capture.yaml."""

from __future__ import annotations

from enum import StrEnum
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from capture.schema import GapRule, ItemType
from core.config import load_yaml


class Placement(StrEnum):
    before_target = "before_target"
    after_target = "after_target"
    by_section = "by_section"


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class MergeConfig(_Strict):
    duplicate_threshold: float = Field(ge=0.0, le=1.0)
    sequence_step: float = Field(gt=0.0)
    min_sequence_gap: float = Field(gt=0.0)
    answer_placement: dict[GapRule, Placement]
    opening_item_types: list[ItemType]
    early_section_types: list[ItemType]

    @model_validator(mode="after")
    def _every_gap_rule_has_a_placement(self) -> "MergeConfig":
        missing = set(GapRule) - set(self.answer_placement)
        if missing:
            raise ValueError(f"answer_placement is missing gap rules: {sorted(missing)}")
        return self


class GapsConfig(_Strict):
    timeline_gap_skip_types: list[ItemType] = Field(default_factory=list)


class QuestionsConfig(_Strict):
    max_questions_per_round: int = Field(ge=1)
    max_timing_questions_per_round: int = Field(ge=0)
    context_window: int = Field(ge=0)


class LinkerConfig(_Strict):
    top_k: int = Field(ge=1)


class SummarizerConfig(_Strict):
    max_words: int = Field(ge=50)


class ExtractorConfig(_Strict):
    max_input_chars: int = Field(ge=500)


class LLMConfig(_Strict):
    validation_retries: int = Field(ge=0)


class PairCheckConfig(_Strict):
    enabled: bool
    min_similarity: float = Field(ge=0.0, le=1.0)
    top_k: int = Field(ge=1)


class HarnessConfig(_Strict):
    rounds: int = Field(ge=1)
    matcher: Literal["embedding", "llm"]
    expert_match_threshold: float = Field(ge=0.0, le=1.0)
    recovery_threshold: float = Field(ge=0.0, le=1.0)
    near_miss_floor: float = Field(ge=0.0, le=1.0)


class CaptureConfig(_Strict):
    db_path: str
    merge: MergeConfig
    gaps: GapsConfig
    questions: QuestionsConfig
    linker: LinkerConfig
    summarizer: SummarizerConfig
    extractor: ExtractorConfig
    llm: LLMConfig
    pair_check: PairCheckConfig
    harness: HarnessConfig


def load_capture_config(path: str | Path = "capture.yaml") -> CaptureConfig:
    return CaptureConfig.model_validate(load_yaml(path))
