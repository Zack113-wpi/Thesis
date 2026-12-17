"""Live T8 check against the real API (run with: pytest -m live -s tests/test_live_e2e.py).

One small end-to-end run through the CLI with the real agents: the C6 scenario with 2 question rounds,
the compile, one `reasonable` session on the unreviewed lesson (`--allow-unreviewed`, as a test run
may), and the combined report. Capture is not deterministic; if it gives no turning point, the compile
stops and the test checks that the report says so instead; likewise if the lesson fails a structural check
(then it is skipped, saying so: the sessions did not run). Costs about $0.20 at the (unverified) prices in models.yaml.
"""

from __future__ import annotations

import os

import pytest
from typer.testing import CliRunner

from core.config import REPO_ROOT, load_env
from e2e.cli import app
from e2e.pipeline import Run

load_env()
pytestmark = [pytest.mark.live,
              pytest.mark.skipif(not os.environ.get("OPENAI_API_KEY"), reason="OPENAI_API_KEY not set")]


def test_a_small_end_to_end_run_goes_from_the_scenario_to_the_report(tmp_path):
    folder, report = tmp_path / "run", tmp_path / "t8_live.md"
    result = CliRunner().invoke(app, ["run", str(REPO_ROOT / "data/cases/pump_low_flow"), "--folder", str(folder),
                                      "--report", str(report), "--rounds", "2", "--personas", "reasonable",
                                      "--sessions", "1", "--allow-unreviewed", "--quiet"])
    print(result.output)
    state = Run.load(folder).state
    text = report.read_text()
    print(text)
    assert state.capture.rounds == 2 and state.capture.questions > 0
    if state.compile.error:  # capture is not deterministic: a case with no turning point cannot compile
        assert result.exit_code == 1 and "turning point" in state.compile.error
        assert "- **Lesson:** compile failed: " in text and "\n## 1. Capture\n" in text
        return
    if state.review is None:  # the lesson failed a structural check: the run stops, and the report says why
        assert result.exit_code == 1 and "structural check(s)" in result.output
        assert "- **Stopped before the sessions:** the lesson fails " in text and "\n## 2. The lesson\n" in text
        pytest.skip("the compiled lesson failed a structural check, so the sessions did not run (report written)")
    assert result.exit_code == 0, result.output
    assert state.compile.stages >= 1 and state.compile.problems == 0
    assert state.review.reviewed is False and len(state.sims.sessions) == 1
    assert text.split("\n")[0].endswith("LESSON NOT REVIEWED (--allow-unreviewed)")
    for heading in ("## 1. Capture", "## 2. The lesson", "## 3. Simulated sessions",
                    "## 4. Follow-up questions for the expert", "## 5. Cost per phase"):
        assert f"\n{heading}\n" in text
