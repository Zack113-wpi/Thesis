"""LLM client shared by every agent.

    result = llm.call("capture.extractor", ExtractorOutput, variables, context={...})

1. loads prompts/<half>/<agent>.md and fills its {{placeholders}}
2. looks up the agent's model, host and key variable in config/models.yaml
3. asks for structured output: a strict JSON schema (json_schema mode) or the
   schema written into the prompt (json_object mode, for other hosts)
4. validates the output with the Pydantic model, plus an optional `check`
   function for rules a schema can't express (e.g. "cited IDs must exist")
5. on failure, retries once with the problems appended; then gives up and
   returns a result whose `value` is None, so the caller can skip or fall back
6. logs every attempt to llm_calls

Keys are read from the environment variable named in models.yaml, only when
a client is first created, and are never logged.
"""

from __future__ import annotations

import json
import os
import time
from dataclasses import dataclass, field
from typing import Any, Callable, Generic, Protocol, TypeVar

from pydantic import BaseModel, ValidationError

from core.calllog import CallLogger, redact
from core.model_config import AgentModel, ModelsConfig, RequestConfig, StructuredMode
from core.prompts import load_prompt

T = TypeVar("T", bound=BaseModel)


class MissingKeyError(RuntimeError):
    pass


@dataclass
class Completion:
    text: str
    model: str
    input_tokens: int = 0
    cached_tokens: int = 0
    output_tokens: int = 0
    reasoning_tokens: int = 0
    finish_reason: str = "stop"
    refusal: str | None = None


class Backend(Protocol):
    def complete(self, agent: str, cfg: AgentModel, messages: list[dict], response_format: dict) -> Completion:
        ...


@dataclass
class LLMResult(Generic[T]):
    value: T | None
    call_ids: list[int] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return self.value is not None


# ---------------------------------------------------------------------------
# Structured-output schema
# ---------------------------------------------------------------------------


def strict_schema(model: type[BaseModel]) -> dict:
    """JSON schema in the form strict structured outputs require: every object
    lists all its properties as required and allows no others; no defaults."""
    schema = model.model_json_schema()

    def walk(node: Any) -> None:
        if isinstance(node, dict):
            node.pop("default", None)
            if node.get("type") == "object" and "properties" in node:
                node["additionalProperties"] = False
                node["required"] = list(node["properties"])
            for value in node.values():
                walk(value)
        elif isinstance(node, list):
            for value in node:
                walk(value)

    walk(schema)
    return schema


def _short_errors(exc: ValidationError, limit: int = 12) -> list[str]:
    errors = [f"{'.'.join(map(str, e['loc'])) or '(root)'}: {e['msg']}" for e in exc.errors()]
    return errors[:limit] + ([f"... and {len(errors) - limit} more"] if len(errors) > limit else [])


# ---------------------------------------------------------------------------
# OpenAI-compatible backend
# ---------------------------------------------------------------------------


def make_openai_client(base_url: str, api_key_env: str, request: RequestConfig):
    from openai import OpenAI

    api_key = os.environ.get(api_key_env)
    if not api_key:
        raise MissingKeyError(
            f"The environment variable {api_key_env} is not set. Put it in .env (see .env.example).")
    return OpenAI(base_url=base_url, api_key=api_key, timeout=request.timeout_s,
                  max_retries=request.max_api_retries)


class OpenAIBackend:
    """Chat Completions on OpenAI or any OpenAI-compatible host."""

    def __init__(self, request: RequestConfig):
        self.request = request
        self._clients: dict[tuple[str, str], Any] = {}

    def _client(self, cfg: AgentModel):
        key = (cfg.base_url, cfg.api_key_env)
        if key not in self._clients:
            self._clients[key] = make_openai_client(cfg.base_url, cfg.api_key_env, self.request)
        return self._clients[key]

    def complete(self, agent: str, cfg: AgentModel, messages: list[dict], response_format: dict) -> Completion:
        resp = self._client(cfg).chat.completions.create(
            model=cfg.model, messages=messages, response_format=response_format, **cfg.params)
        choice = resp.choices[0]
        usage = resp.usage
        prompt_details = getattr(usage, "prompt_tokens_details", None)
        completion_details = getattr(usage, "completion_tokens_details", None)
        return Completion(
            text=choice.message.content or "",
            model=resp.model,
            input_tokens=usage.prompt_tokens if usage else 0,
            cached_tokens=(getattr(prompt_details, "cached_tokens", 0) or 0) if prompt_details else 0,
            output_tokens=usage.completion_tokens if usage else 0,
            reasoning_tokens=(getattr(completion_details, "reasoning_tokens", 0) or 0) if completion_details else 0,
            finish_reason=choice.finish_reason or "stop",
            refusal=getattr(choice.message, "refusal", None),
        )


# ---------------------------------------------------------------------------
# Client
# ---------------------------------------------------------------------------


class LLMClient:
    def __init__(self, models: ModelsConfig, call_log: CallLogger, backend: Backend, retries: int = 1):
        self.models = models
        self.call_log = call_log
        self.backend = backend
        self.retries = retries

    def call(
        self,
        agent: str,
        output_model: type[T],
        variables: dict[str, object],
        context: dict | None = None,
        check: Callable[[T], list[str]] | None = None,
    ) -> LLMResult[T]:
        return self._run(agent, output_model, load_prompt(agent).render(variables), context, check)

    def replay(
        self,
        agent: str,
        output_model: type[T],
        messages: list[dict],
        context: dict | None = None,
        check: Callable[[T], list[str]] | None = None,
    ) -> LLMResult[T]:
        """Send messages logged by an earlier call again, unchanged, to the model the agent resolves to
        now (P3: the same classifier inputs on another tier). Validation, the retry and logging are the
        same as in `call`."""
        return self._run(agent, output_model, [dict(m) for m in messages], context, check)

    def _run(self, agent, output_model, messages, context, check) -> LLMResult:
        cfg = self.models.resolve(agent)
        prompt = load_prompt(agent)
        schema = strict_schema(output_model)
        if cfg.structured_mode == StructuredMode.json_schema:
            response_format = {"type": "json_schema",
                               "json_schema": {"name": output_model.__name__, "schema": schema, "strict": True}}
        else:
            note = "\n\nRespond with only a JSON object that matches this JSON Schema:\n" + json.dumps(schema)
            if not messages[0]["content"].endswith(note):  # a replayed json_object call has it already
                messages[0]["content"] += note
            response_format = {"type": "json_object"}

        result: LLMResult = LLMResult(value=None)
        for attempt in range(1, self.retries + 2):
            started = time.monotonic()
            try:
                completion = self.backend.complete(agent, cfg, messages, response_format)
            except MissingKeyError:
                raise
            except Exception as exc:  # network, auth, server errors (after the SDK's own retries)
                result.call_ids.append(self._log(agent, cfg, prompt, messages, None, None, "api_error",
                                                 f"{type(exc).__name__}: {exc}", attempt, started, context))
                result.problems = [f"API error: {redact(str(exc))}"]
                return result

            parsed: T | None = None
            if completion.refusal:
                problems = [f"model refused: {completion.refusal}"]
            elif completion.finish_reason == "length":
                problems = ["output was cut off at the length limit"]
            else:
                try:
                    parsed = output_model.model_validate_json(completion.text)
                    problems = check(parsed) if check else []
                except ValidationError as exc:
                    problems = _short_errors(exc)

            status = "ok" if not problems else ("refused" if completion.refusal else "invalid")
            result.call_ids.append(self._log(agent, cfg, prompt, messages, completion, parsed, status,
                                             "; ".join(problems), attempt, started, context))
            if not problems:
                result.value = parsed
                result.problems = []
                return result
            result.problems = problems
            if completion.refusal:
                return result
            messages = messages + [
                {"role": "assistant", "content": completion.text},
                {"role": "user", "content": "Your output was rejected for these reasons:\n- "
                 + "\n- ".join(problems) + "\nReturn the complete corrected JSON object."},
            ]
        return result

    def _log(self, agent, cfg, prompt, messages, completion, parsed, status, error, attempt, started, context) -> int:
        return self.call_log.log(
            agent=agent,
            model=completion.model if completion else cfg.model,
            base_url=cfg.base_url,
            prompt_file=prompt.relpath,
            prompt_sha=prompt.sha,
            messages=messages,
            raw_output=completion.text if completion else "none",
            parsed_output=parsed.model_dump(mode="json") if parsed is not None else None,
            status=status,
            error=error,
            attempt=attempt,
            input_tokens=completion.input_tokens if completion else 0,
            cached_tokens=completion.cached_tokens if completion else 0,
            output_tokens=completion.output_tokens if completion else 0,
            reasoning_tokens=completion.reasoning_tokens if completion else 0,
            latency_ms=int((time.monotonic() - started) * 1000),
            context=context,
        )
