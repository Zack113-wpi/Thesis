"""Test doubles for the LLM backend."""

from __future__ import annotations

import json
from typing import Any

from pydantic import BaseModel

from core.llm import Completion


class FakeBackend:
    """Scripted stand-in for the API. Per agent, a queue of responses:
    a str (raw text), a dict or Pydantic model (sent as JSON), a Completion,
    an Exception (raised), or a callable(messages) returning any of these.

    An agent in DEFAULTS that a test never scripts gets its default: the Q16 pair
    checker runs after every merge, so unscripted tests see "different". Once a
    test scripts an agent, its queue is strict.
    """

    DEFAULTS: dict[str, Any] = {"capture.pair_checker": {"verdict": "different", "note": "test default"}}

    def __init__(self, scripts: dict[str, list[Any]] | None = None):
        self.scripts: dict[str, list[Any]] = {k: list(v) for k, v in (scripts or {}).items()}
        self.calls: list[dict] = []

    def add(self, agent: str, *responses: Any) -> "FakeBackend":
        self.scripts.setdefault(agent, []).extend(responses)
        return self

    def complete(self, agent, cfg, messages, response_format) -> Completion:
        self.calls.append({"agent": agent, "model": cfg.model, "messages": [dict(m) for m in messages],
                           "response_format": response_format})
        queue = self.scripts.get(agent)
        if queue is None and agent in self.DEFAULTS:
            response = self.DEFAULTS[agent]
        elif not queue:
            raise AssertionError(f"FakeBackend: no scripted response left for {agent}")
        else:
            response = queue.pop(0)
        if callable(response) and not isinstance(response, type):
            response = response(messages)
        if isinstance(response, Exception):
            raise response
        if isinstance(response, Completion):
            return response
        if isinstance(response, BaseModel):
            text = response.model_dump_json()
        elif isinstance(response, str):
            text = response
        else:
            text = json.dumps(response)
        prompt_chars = sum(len(m["content"]) for m in messages)
        return Completion(text=text, model=cfg.model, input_tokens=prompt_chars // 4, output_tokens=len(text) // 4)

    def calls_for(self, agent: str) -> list[dict]:
        return [c for c in self.calls if c["agent"] == agent]
