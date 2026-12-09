"""Live C2 check against the real API (run with: pytest -m live). Costs about $0.06."""

import os
import re

import pytest

from capture.runtime import build_capture
from core.config import REPO_ROOT, load_env

load_env()
pytestmark = [pytest.mark.live,
              pytest.mark.skipif(not os.environ.get("OPENAI_API_KEY"), reason="OPENAI_API_KEY not set")]


def test_sample_report_end_to_end(tmp_path):
    capture = build_capture(tmp_path / "capture.db")
    text = (REPO_ROOT / "data/inputs/sample_press_report.md").read_text(encoding="utf-8")
    result = capture.pipeline.ingest("press4", text, "document")

    assert result.failed_chunks == 0 and len(result.created) >= 10
    observations = [r for r in capture.store.get_case_records("press4") if r.item_type == "observation"]
    with_numbers = [r for r in observations if re.search(r"\d", r.content)]
    assert all(r.raw_value != "none" for r in with_numbers), [r.content for r in with_numbers if r.raw_value == "none"]
    assert sum(r.raw_value != "none" for r in observations) >= 5  # the report has at least 8 readings

    summary = capture.store.get_summary("press4")
    ids = {r.record_id for r in capture.store.get_case_records("press4")}
    assert summary is not None and set(summary.cited_record_ids) <= ids
    assert {row["status"] for row in capture.call_log.rows()} == {"ok"}
