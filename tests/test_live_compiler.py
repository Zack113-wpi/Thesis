"""Live T6 check against the real API (run with: pytest -m live -s tests/test_live_compiler.py).

Compiles the C6 case (pump-p101, restored from its export) with the real compiler agents and
embeddings, and prints the compile report. Costs about $0.03 at the (unverified) prices in models.yaml.
"""

from __future__ import annotations

import os

import pytest

from core.config import load_env
from tests.case_fixture import c6_database
from tutor.compiler import LessonCompiler, format_compile_report
from tutor.runtime import build_tutor

load_env()
pytestmark = [pytest.mark.live,
              pytest.mark.skipif(not os.environ.get("OPENAI_API_KEY"), reason="OPENAI_API_KEY not set")]


def test_the_c6_case_compiles_live_to_a_lesson_that_passes_its_checks(tmp_path):
    app = build_tutor(tutor_db=tmp_path / "tutor.db", capture_db=c6_database(tmp_path / "capture.db"))
    result = LessonCompiler(app.llm, app.reader, app.config, app.embedder).compile("pump-p101")
    print(format_compile_report(result))
    L = result.lesson
    assert result.problems == []
    assert (L.lesson_id, L.version, L.reviewed, len(L.stages)) == ("pump_p101", 1, False, 1)
    assert any("trigger is unknown, so the LLM proposed it (Q30)" in f for f in result.flags)
    assert L.key_terms and len(L.excluded) == 16
    assert sum(1 for s in L.stages for c in s.requestable_checks if c.is_trigger) == 1
