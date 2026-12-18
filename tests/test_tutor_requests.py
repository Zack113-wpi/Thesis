"""P4 (Q51 a), tutor side: `tutor requests` groups a lesson's "Not recorded in this case" requests and writes
the novice-requests file for `capture requests`. Offline (hashing embedder, or fixed vectors)."""

from __future__ import annotations

import numpy as np
import pytest
from typer.testing import CliRunner

from core.embeddings import HashingEmbedder
from core.handoff import dump_requests, parse_requests
from tests.tutor_fixture import LESSON_FILE
from tutor import cli
from tutor.lesson import load_lesson
from tutor.requests import (
    NoRequestsError,
    _unique_key,
    export_requests,
    format_requests,
    group_texts,
)
from tutor.store import TutorStore

ROWS = [  # session, text, best check, score
    ("S1", "coupling fasteners", "s1-alignment", 0.55),
    ("S1", "discharge pressure", "s1-flow", 0.61),
    ("S2", "coupling fasteners after shutdown", "s1-alignment", 0.62),
    ("S1", "coupling fasteners", "s1-alignment", 0.55),
    ("S2", "other clues", "no-such-check", 0.30),
    ("S3", "motor end vibration", "s1-spectrum", 0.58),  # S3 ran version 2
]


@pytest.fixture
def lesson():
    return load_lesson(LESSON_FILE)


def fill(store: TutorStore, lesson) -> None:
    for version in (1, 1, 2):
        store.add_session("L1", lesson.lesson_id, version, lesson.case_id, "coach")
    store.add_session("L1", "another_lesson", 1, lesson.case_id, "coach")  # S4
    for turn, (session, text, check, score) in enumerate(ROWS, start=1):
        store.add_unmatched(session, lesson.lesson_id, lesson.case_id, turn, "s1", "N1", text, check, score)
    store.add_unmatched("S4", "another_lesson", lesson.case_id, 1, "s1", "N1", "coupling fasteners", "x", 0.5)
    store.conn.commit()


@pytest.fixture
def store(tmp_path, lesson):
    s = TutorStore.open(tmp_path / "tutor.db")
    fill(s, lesson)
    yield s
    s.conn.close()


class Fixed:
    """An embedder with given vectors."""

    model_name = "fixed"

    def __init__(self, vectors: dict[str, list[float]]):
        self.vectors = vectors

    def embed(self, texts, context=None):
        return np.asarray([self.vectors[t] for t in texts], dtype=np.float32)


def test_groups_are_connected_components():
    a, b, c, d = [1.0, 0.0, 0.0], [0.8, 0.6, 0.0], [0.28, 0.96, 0.0], [0.0, 0.0, 1.0]
    # a~b 0.80, b~c 0.80, a~c 0.28: one group through b; d alone
    embedder = Fixed({"a": a, "b": b, "c": c, "d": d})
    assert group_texts(["a", "d", "c", "b"], embedder, 0.7) == [[0, 2, 3], [1]]
    assert group_texts(["a", "c"], embedder, 0.7) == [[0], [1]]
    assert group_texts([], embedder, 0.7) == []


def test_export_groups_the_lessons_requests_at_its_version(store, lesson):
    data = export_requests(store.conn, lesson, HashingEmbedder(), 0.7)
    assert data.sessions == ["S1", "S2"] and (data.case_id, data.lesson_version) == ("pump-p101-ref", 1)
    coupling, pressure, clues = data.groups
    assert coupling.key == "coupling-fasteners" and coupling.times == 3 and coupling.sessions == ["S1", "S2"]
    assert [(r.text, r.times) for r in coupling.requests] == [("coupling fasteners", 2),
                                                               ("coupling fasteners after shutdown", 1)]
    assert coupling.closest.model_dump() == {"check_id": "s1-alignment", "name": "Laser alignment check",
                                             "score": 0.62, "record_id": "R14"}
    assert pressure.key == "discharge-pressure" and pressure.closest.record_id == "R25"
    assert clues.closest is None          # the logged check is not in this lesson
    assert parse_requests(dump_requests(data)) == data
    text = format_requests(data)
    assert "3 group(s) of 5 'not recorded' request(s) in 2 session(s)" in text and "closest: none" in text


def test_chosen_sessions_and_nothing_to_export(store, lesson):
    data = export_requests(store.conn, lesson, HashingEmbedder(), 0.7, sessions=["S3"])
    assert [g.key for g in data.groups] == ["motor-end-vibration"] and data.sessions == ["S3"]
    with pytest.raises(NoRequestsError, match="no 'not recorded' requests in 1 session"):
        export_requests(store.conn, lesson, HashingEmbedder(), 0.7, sessions=["S4"])  # another lesson's session


def test_keys_stay_unique():
    taken: set[str] = set()
    assert [_unique_key(t, taken) for t in ("Coupling fasteners", "coupling: fasteners", "coupling fasteners!")] \
        == ["coupling-fasteners", "coupling-fasteners-2", "coupling-fasteners-3"]


def test_cli_writes_the_file(store, lesson, tmp_path, monkeypatch):
    monkeypatch.setattr(cli, "_requests_embedder", lambda s: HashingEmbedder())
    runner, db, out = CliRunner(), str(tmp_path / "tutor.db"), tmp_path / "requests.json"
    result = runner.invoke(cli.app, ["requests", "--lesson", "pump_low_flow_mock", "--tutor-db", db, "--out", str(out)])
    assert result.exit_code == 0, result.output
    assert "coupling-fasteners: 3 time(s), 2 session(s); closest: Laser alignment check (R14, 0.62)" in result.output
    assert "capture requests --case pump-p101-ref --file" in result.output
    assert parse_requests(out.read_text(encoding="utf-8")).groups[0].key == "coupling-fasteners"

    result = runner.invoke(cli.app, ["requests", "--lesson", "pump_low_flow_mock", "--tutor-db", db, "--out", str(out),
                                     "--sessions", "S3, S9"])
    assert result.exit_code == 1 and "No session S9" in result.output
    result = runner.invoke(cli.app, ["requests", "--lesson", "pump_low_flow_mock", "--tutor-db", db, "--out", str(out),
                                     "--sessions", "S4"])
    assert result.exit_code == 1 and "Nothing to write" in result.output
