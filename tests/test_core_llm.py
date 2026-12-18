"""C2: LLM client, prompts, model config, call log and costs (all offline)."""

import json
from types import SimpleNamespace

import pytest
from pydantic import BaseModel

from capture.extractor import ExtractorOutput
from core.calllog import CallLogger, redact
from core.costs import cost_report
from core.db import connect
from core.llm import Completion, LLMClient, MissingKeyError, OpenAIBackend, make_openai_client, strict_schema
from core.model_config import AgentModel, ModelsConfig, load_models_config
from core.prompts import load_prompt
from tests.fakes import FakeBackend


class Answer(BaseModel):
    verdict: str
    score: int


@pytest.fixture
def models():
    return load_models_config()


@pytest.fixture
def call_log():
    return CallLogger(connect(":memory:"))


@pytest.fixture
def prompt_file(tmp_path, monkeypatch):
    """A throwaway prompt for agent 'test.judge'."""
    (tmp_path / "test").mkdir()
    (tmp_path / "test" / "judge.md").write_text("## system\nJudge {{thing}}.\n\n## user\nThing: {{thing}}\n")
    monkeypatch.setattr("core.prompts.PROMPTS_DIR", tmp_path)
    return tmp_path


def client_for(models, call_log, backend, structured_mode="json_schema"):
    spec = {"base_url": "https://api.example/v1", "model": "fake-model", "api_key_env": "FAKE_KEY",
            "structured_mode": structured_mode, "params": {}}
    models = models.model_copy(update={"agents": {**models.agents, "test.judge": AgentModel(**spec)}})
    return LLMClient(models, call_log, backend, retries=1)


# ---------------------------------------------------------------------------
# Schema and prompts
# ---------------------------------------------------------------------------


def test_strict_schema_requires_every_property_and_forbids_extras():
    schema = strict_schema(ExtractorOutput)

    def objects(node):
        if isinstance(node, dict):
            if node.get("type") == "object" and "properties" in node:
                yield node
            for v in node.values():
                yield from objects(v)
        elif isinstance(node, list):
            for v in node:
                yield from objects(v)

    found = list(objects(schema))
    assert len(found) >= 3  # output, record, relation
    for obj in found:
        assert obj["additionalProperties"] is False
        assert set(obj["required"]) == set(obj["properties"])
    assert "default" not in json.dumps(schema)


def test_prompt_files_have_both_sections_and_render():
    prompt = load_prompt("capture.extractor")
    assert prompt.placeholders() == {"input_kind", "input_text", "case_summary", "answer_context"}
    messages = prompt.render({"input_kind": "document", "input_text": "TEXT", "case_summary": "SUM",
                              "answer_context": "CTX"})
    assert [m["role"] for m in messages] == ["system", "user"]
    assert "## Item types" in messages[0]["content"]  # inner headings stay in the system section
    assert "TEXT" in messages[1]["content"] and "{{" not in messages[1]["content"]
    assert len(prompt.sha) == 64


def test_missing_prompt_variable_is_an_error():
    with pytest.raises(KeyError, match="input_text"):
        load_prompt("capture.extractor").render({"input_kind": "document", "case_summary": "", "answer_context": ""})


# ---------------------------------------------------------------------------
# Model config and costs
# ---------------------------------------------------------------------------


def test_every_agent_resolves_to_a_model(models):
    for agent in models.agents:
        cfg = models.resolve(agent)
        assert cfg.model and cfg.base_url.startswith("https://") and cfg.api_key_env == "OPENAI_API_KEY"
    assert models.resolve("tutor.frame_classifier").model == models.tiers["strong"].model


def test_unknown_tier_is_rejected(models):
    raw = models.model_dump(mode="json")
    raw["agents"]["capture.extractor"] = "medium"
    with pytest.raises(ValueError, match="unknown tier"):
        ModelsConfig.model_validate(raw)


def test_price_lookup_falls_back_from_dated_snapshot(models):
    assert models.price("gpt-6.2-sol-2026-12-01") == models.price("gpt-6.2-sol")
    assert models.price("no-such-model") is None


def test_cost_report_totals_tokens_and_dollars(models, call_log):
    base = dict(base_url="x", prompt_file="p", prompt_sha="s", messages=[], raw_output="{}", parsed_output=None,
                status="ok", error="", attempt=1, cached_tokens=0, reasoning_tokens=0, latency_ms=5)
    call_log.log(agent="capture.extractor", model="gpt-6.2-sol", input_tokens=1_000_000, output_tokens=100_000,
                 context={"case_id": "a"}, **base)
    call_log.log(agent="capture.summarizer", model="gpt-6-luna", input_tokens=2_000_000, output_tokens=0,
                 context={"case_id": "b"}, **base)
    report = cost_report(call_log.conn, models)
    sol, luna = models.price("gpt-6.2-sol"), models.price("gpt-6-luna")
    assert report["total_cost_usd"] == pytest.approx(sol.input + 0.1 * sol.output + 2 * luna.input)
    only_a = cost_report(call_log.conn, models, case_id="a")
    assert [r["agent"] for r in only_a["rows"]] == ["capture.extractor"]


# ---------------------------------------------------------------------------
# Client behaviour
# ---------------------------------------------------------------------------


def test_valid_output_is_parsed_and_logged(models, call_log, prompt_file):
    backend = FakeBackend({"test.judge": [{"verdict": "fine", "score": 3}]})
    result = client_for(models, call_log, backend).call("test.judge", Answer, {"thing": "x"}, context={"case_id": "c"})
    assert result.ok and result.value == Answer(verdict="fine", score=3)
    [row] = call_log.rows()
    assert (row["agent"], row["model"], row["status"], row["attempt"]) == ("test.judge", "fake-model", "ok", 1)
    assert row["prompt_file"].endswith("test/judge.md") and len(row["prompt_sha"]) == 64
    assert json.loads(row["parsed_output"]) == {"verdict": "fine", "score": 3}
    assert json.loads(row["context"]) == {"case_id": "c"} and row["input_tokens"] > 0
    assert backend.calls[0]["response_format"]["type"] == "json_schema"


def test_invalid_output_is_retried_once_with_the_errors(models, call_log, prompt_file):
    backend = FakeBackend({"test.judge": ['{"verdict": "fine"}', {"verdict": "fine", "score": 1}]})
    result = client_for(models, call_log, backend).call("test.judge", Answer, {"thing": "x"})
    assert result.ok and len(result.call_ids) == 2
    assert [r["status"] for r in call_log.rows()] == ["invalid", "ok"]
    retry_messages = backend.calls[1]["messages"]
    assert retry_messages[-2]["role"] == "assistant" and "score" in retry_messages[-1]["content"]


def test_gives_up_after_the_retry(models, call_log, prompt_file):
    backend = FakeBackend({"test.judge": ["not json", "still not json"]})
    result = client_for(models, call_log, backend).call("test.judge", Answer, {"thing": "x"})
    assert result.value is None and result.problems
    assert [r["status"] for r in call_log.rows()] == ["invalid", "invalid"]


def test_check_function_problems_trigger_the_retry(models, call_log, prompt_file):
    backend = FakeBackend({"test.judge": [{"verdict": "fine", "score": 99}, {"verdict": "fine", "score": 5}]})
    result = client_for(models, call_log, backend).call(
        "test.judge", Answer, {"thing": "x"}, check=lambda a: ["score must be at most 10"] if a.score > 10 else [])
    assert result.value.score == 5
    assert "score must be at most 10" in call_log.rows()[0]["error"]


def test_truncated_output_is_retried(models, call_log, prompt_file):
    cut = Completion(text='{"verdict": "fi', model="fake-model", finish_reason="length")
    backend = FakeBackend({"test.judge": [cut, {"verdict": "fine", "score": 2}]})
    assert client_for(models, call_log, backend).call("test.judge", Answer, {"thing": "x"}).ok


def test_refusal_is_logged_and_not_retried(models, call_log, prompt_file):
    backend = FakeBackend({"test.judge": [Completion(text="", model="fake-model", refusal="cannot help")]})
    result = client_for(models, call_log, backend).call("test.judge", Answer, {"thing": "x"})
    assert result.value is None
    assert [r["status"] for r in call_log.rows()] == ["refused"]


def test_api_errors_are_logged_with_keys_redacted(models, call_log, prompt_file):
    backend = FakeBackend({"test.judge": [RuntimeError("Incorrect API key provided: sk-proj-abc123****wxyz")]})
    result = client_for(models, call_log, backend).call("test.judge", Answer, {"thing": "x"})
    assert result.value is None
    [row] = call_log.rows()
    assert row["status"] == "api_error" and "abc123" not in row["error"] and "[redacted]" in row["error"]


def test_json_object_mode_puts_the_schema_in_the_prompt(models, call_log, prompt_file):
    backend = FakeBackend({"test.judge": [{"verdict": "fine", "score": 3}]})
    assert client_for(models, call_log, backend, "json_object").call("test.judge", Answer, {"thing": "x"}).ok
    sent = backend.calls[0]
    assert sent["response_format"] == {"type": "json_object"}
    assert "JSON Schema" in sent["messages"][0]["content"] and '"score"' in sent["messages"][0]["content"]


def test_replay_sends_the_logged_messages_unchanged_and_logs_like_a_call(models, call_log, prompt_file):
    """P3: logged messages go again to the agent's model; validation, the retry and the log are as in call."""
    backend = FakeBackend({"test.judge": [{"verdict": "fine", "score": 3},
                                          '{"verdict": "x"}', {"verdict": "ok", "score": 1}]})
    client = client_for(models, call_log, backend)
    client.call("test.judge", Answer, {"thing": "x"})
    logged = json.loads(call_log.rows()[0]["messages"])
    result = client.replay("test.judge", Answer, logged, context={"replay_of": 1})
    assert result.ok and result.value.score == 1 and len(result.call_ids) == 2
    assert backend.calls[1]["messages"] == logged and backend.calls[1]["response_format"]["type"] == "json_schema"
    assert backend.calls[2]["messages"][-1]["role"] == "user" and "score" in backend.calls[2]["messages"][-1]["content"]
    rows = call_log.rows()
    assert [(r["status"], r["attempt"]) for r in rows[1:]] == [("invalid", 1), ("ok", 2)]
    assert json.loads(rows[1]["context"]) == {"replay_of": 1} and rows[1]["prompt_sha"] == rows[0]["prompt_sha"]
    assert json.loads(rows[0]["messages"]) == logged  # the replay did not change the caller's list


def test_replay_of_a_json_object_call_does_not_repeat_the_schema(models, call_log, prompt_file):
    backend = FakeBackend({"test.judge": [{"verdict": "fine", "score": 3}, {"verdict": "fine", "score": 4}]})
    client = client_for(models, call_log, backend, "json_object")
    client.call("test.judge", Answer, {"thing": "x"})
    logged = json.loads(call_log.rows()[0]["messages"])
    assert client.replay("test.judge", Answer, logged).ok
    assert backend.calls[1]["messages"][0]["content"].count("JSON Schema") == 1


def test_redact_handles_plain_masked_and_bearer_keys():
    assert redact("key sk-abcdef123456 used") == "key sk-[redacted] used"
    assert "XYZ" not in redact("Authorization: Bearer XYZ123456789")


def test_missing_key_names_the_variable_only(monkeypatch, models):
    monkeypatch.delenv("FAKE_KEY", raising=False)
    with pytest.raises(MissingKeyError, match="FAKE_KEY is not set"):
        make_openai_client("https://api.example/v1", "FAKE_KEY", models.request)


def test_real_backend_never_writes_the_key_anywhere(monkeypatch, models, call_log, prompt_file):
    secret = "sk-test-SECRET-0123456789"
    monkeypatch.setenv("FAKE_KEY", secret)
    backend = OpenAIBackend(models.request)
    sent = {}

    def create(**kwargs):
        sent.update(kwargs)
        message = SimpleNamespace(content='{"verdict": "ok", "score": 1}', refusal=None)
        usage = SimpleNamespace(prompt_tokens=10, completion_tokens=5, prompt_tokens_details=None,
                                completion_tokens_details=SimpleNamespace(reasoning_tokens=2))
        return SimpleNamespace(model="fake-model", usage=usage,
                               choices=[SimpleNamespace(message=message, finish_reason="stop")])

    client = make_openai_client("https://api.example/v1", "FAKE_KEY", models.request)
    client.chat.completions.create = create  # no network
    backend._clients[("https://api.example/v1", "FAKE_KEY")] = client

    result = client_for(models, call_log, backend).call("test.judge", Answer, {"thing": "x"})
    assert result.ok and sent["model"] == "fake-model"
    row = call_log.rows()[0]
    assert row["reasoning_tokens"] == 2
    dump = json.dumps(call_log.rows())
    assert secret not in dump and "SECRET" not in dump
