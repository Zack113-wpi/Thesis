"""The novice-requests file (P4, Q51 a): the only link from the tutor back to capture.

`tutor requests` writes it from a tutor database: the requests the novices made that the lesson had no
check for ("Not recorded in this case", logged to `unmatched_requests`), grouped, each group with the
lesson check closest to it and the case record behind that check. `capture requests` stores it as an
input of kind `novice_requests`, and the `novice_request` gap rule opens one gap per group.

Both halves import this module; neither imports the other. Capture never reads tutor.db, and the tutor
still reads capture only through `capture.retrieval`.
"""

from __future__ import annotations

import json
import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

FORMAT = "novice_requests/1"
NONE = "none"


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class RequestText(_Strict):
    text: str = Field(min_length=1)
    times: int = Field(ge=1)


class ClosestCheck(_Strict):
    """The lesson check most similar to the group's requests (from the request handler's own scores)."""

    check_id: str
    name: str
    score: float
    record_id: str  # the case record the check's result comes from


class RequestGroup(_Strict):
    key: str = Field(min_length=1, pattern=r"^[a-z0-9-]+$")  # stable across files: a slug of the first request
    requests: list[RequestText] = Field(min_length=1)  # most asked first
    times: int = Field(ge=1)
    sessions: list[str] = Field(min_length=1)
    stages: list[str]
    closest: ClosestCheck | None = None

    @model_validator(mode="after")
    def _times_add_up(self) -> RequestGroup:
        if self.times != sum(r.times for r in self.requests):
            raise ValueError(f"group {self.key}: times is {self.times}, but its requests add up to "
                             f"{sum(r.times for r in self.requests)}")
        return self


class NoviceRequestsFile(_Strict):
    format: Literal["novice_requests/1"] = FORMAT
    case_id: str = Field(min_length=1)
    lesson_id: str = Field(min_length=1)
    lesson_version: int = Field(ge=1)
    sessions: list[str]
    created: str
    group_threshold: float = Field(gt=0, le=1)  # requests at least this similar went into one group
    groups: list[RequestGroup]

    @model_validator(mode="after")
    def _keys_unique(self) -> NoviceRequestsFile:
        keys = [g.key for g in self.groups]
        if len(keys) != len(set(keys)):
            raise ValueError("group keys must be unique within a file")
        return self


def request_key(text: str, limit: int = 60) -> str:
    """A group key: the request in lower case, runs of anything but letters and digits as one hyphen."""
    slug = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return (slug[:limit].rstrip("-") or "request")


def dump_requests(data: NoviceRequestsFile) -> str:
    return json.dumps(data.model_dump(mode="json"), indent=2, ensure_ascii=False) + "\n"


def parse_requests(text: str) -> NoviceRequestsFile:
    return NoviceRequestsFile.model_validate_json(text)
