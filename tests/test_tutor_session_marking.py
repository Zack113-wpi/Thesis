"""U2 (Q62): a session records whether its lesson had been reviewed when it started, so sessions run on
an unreviewed lesson ("try before approving") can be told apart in the data."""

from __future__ import annotations

import pytest

from capture.retrieval import CaptureReader
from core.db import connect
from tests.test_tutor_u1 import _old_schema
from tests.tutor_fixture import LESSON_FILE, build_capture_db
from tutor.config import load_tutor_config
from tutor.lesson import load_lesson
from tutor.schema import Mode
from tutor.session import TutorSession
from tutor.store import TutorStore
from tutor.views import session_header


@pytest.fixture(scope="module")
def reader(tmp_path_factory):
    r = CaptureReader(build_capture_db(tmp_path_factory.mktemp("u2mark") / "capture.db"))
    yield r
    r.close()


def start(store, lesson, reader, mode=Mode.coach) -> str:
    session, _ = TutorSession.start(store, lesson, reader, load_tutor_config(), "L1", mode)
    return session.session_id


def test_a_session_records_whether_its_lesson_was_reviewed(reader):
    store = TutorStore(connect(":memory:"))
    unreviewed = load_lesson(LESSON_FILE)
    assert unreviewed.reviewed is False
    reviewed = unreviewed.model_copy(update={"reviewed": True})
    s1, s2 = start(store, unreviewed, reader), start(store, reviewed, reader, Mode.assessment)
    assert store.session(s1)["lesson_reviewed"] == 0 and store.session(s2)["lesson_reviewed"] == 1
    assert "v1 · UNREVIEWED lesson · case" in session_header(store, s1)
    assert "UNREVIEWED" not in session_header(store, s2)


def test_a_session_added_without_the_flag_leaves_it_unrecorded():
    store = TutorStore(connect(":memory:"))
    sid = store.add_session("L1", "lesson", 1, "case", "coach")
    assert store.session(sid)["lesson_reviewed"] is None
    assert "UNREVIEWED" not in session_header(store, sid)


def test_an_old_database_gets_the_column_and_keeps_its_sessions(tmp_path, reader):
    path = tmp_path / "tutor.db"
    conn = connect(path)
    conn.executescript(_old_schema())
    assert "lesson_reviewed" not in {r[1] for r in conn.execute("PRAGMA table_info(sessions)")}
    with conn:
        conn.execute("INSERT INTO sessions VALUES ('S-old', 'L1', 'mock', 1, 'case', 'coach', '2026-12-17T00:00:00Z')")
    conn.close()

    store = TutorStore.open(path)
    assert store.session("S-old")["lesson_reviewed"] is None
    sid = start(store, load_lesson(LESSON_FILE), reader)
    assert store.session(sid)["lesson_reviewed"] == 0
    store.conn.close()
    again = TutorStore.open(path)  # opening it again changes nothing
    assert [r["lesson_reviewed"] for r in again.conn.execute("SELECT * FROM sessions ORDER BY rowid")] == [None, 0]
    with pytest.raises(Exception, match="append-only|not allowed|abort"), again.conn:
        again.conn.execute("UPDATE sessions SET lesson_reviewed = 1")
