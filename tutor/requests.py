"""P4 (Q51 a): the novice-requests file, from a tutor database.

Every request the lesson had no check for ("Not recorded in this case") is logged to `unmatched_requests`
with the closest check and its score. `export_requests` reads the requests of one lesson's sessions,
groups those that ask for the same thing, and writes a `core.handoff.NoviceRequestsFile` for
`capture requests`.

Grouping: the distinct request texts are embedded, and two texts are in one group when their cosine
similarity is at least `request_group_threshold` (config/tutor.yaml), directly or through other texts
(connected components). Code does all of it; no LLM call is made.

Each group lists its texts most asked first; its key is the slug of the most asked text. Its closest
check is the one the handler scored highest for any of its requests, with the case record that check's
result comes from (the record the gap's answers are placed next to). Groups come most asked first.
"""

from __future__ import annotations

import sqlite3
from collections import Counter
from datetime import UTC, datetime

import numpy as np

from core.embeddings import Embedder, normalize
from core.handoff import (
    ClosestCheck,
    NoviceRequestsFile,
    RequestGroup,
    RequestText,
    request_key,
)
from tutor.lesson import Lesson


class NoRequestsError(ValueError):
    pass


def lesson_sessions(conn: sqlite3.Connection, lesson: Lesson) -> list[str]:
    """The sessions that ran this lesson at this version, oldest first."""
    rows = conn.execute("SELECT session_id FROM sessions WHERE lesson_id = ? AND lesson_version = ? ORDER BY rowid",
                        (lesson.lesson_id, lesson.version)).fetchall()
    return [r["session_id"] for r in rows]


def unmatched_rows(conn: sqlite3.Connection, lesson: Lesson, sessions: list[str]) -> list[sqlite3.Row]:
    if not sessions:
        return []
    marks = ",".join("?" * len(sessions))
    return conn.execute(
        f"SELECT * FROM unmatched_requests WHERE lesson_id = ? AND session_id IN ({marks}) ORDER BY id",
        (lesson.lesson_id, *sessions)).fetchall()


def group_texts(texts: list[str], embedder: Embedder, threshold: float,
                context: dict | None = None) -> list[list[int]]:
    """Indexes of `texts` in groups: connected components of cosine >= threshold, in first-index order."""
    if not texts:
        return []
    vectors = normalize(np.asarray(embedder.embed(texts, context=context), dtype=np.float32))
    sims = vectors @ vectors.T
    parent = list(range(len(texts)))

    def root(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for i in range(len(texts)):
        for j in range(i + 1, len(texts)):
            if sims[i, j] >= threshold:
                a, b = root(i), root(j)
                parent[max(a, b)] = min(a, b)
    groups: dict[int, list[int]] = {}
    for i in range(len(texts)):
        groups.setdefault(root(i), []).append(i)
    return list(groups.values())


def _unique_key(text: str, taken: set[str]) -> str:
    base = key = request_key(text)
    n = 2
    while key in taken:
        key = f"{base}-{n}"
        n += 1
    taken.add(key)
    return key


def export_requests(conn: sqlite3.Connection, lesson: Lesson, embedder: Embedder, threshold: float,
                    sessions: list[str] | None = None) -> NoviceRequestsFile:
    """The novice-requests file for `lesson`: by default its sessions at the lesson's version."""
    sessions = list(sessions) if sessions is not None else lesson_sessions(conn, lesson)
    rows = unmatched_rows(conn, lesson, sessions)
    if not rows:
        raise NoRequestsError(f"no 'not recorded' requests in {len(sessions)} session(s) of lesson "
                              f"{lesson.lesson_id}")
    checks = {c.check_id: c for stage in lesson.stages for c in stage.requestable_checks}
    texts = list(dict.fromkeys(r["check_query"] for r in rows))
    index = {t: i for i, t in enumerate(texts)}
    components = group_texts(texts, embedder, threshold,
                             context={"purpose": "novice requests", "lesson_id": lesson.lesson_id})

    groups: list[tuple[int, RequestGroup]] = []
    taken: set[str] = set()
    for component in components:
        members = set(component)
        mine = [r for r in rows if index[r["check_query"]] in members]
        counts = Counter(r["check_query"] for r in mine)
        ordered = sorted(counts, key=lambda t: (-counts[t], index[t]))
        best = max(mine, key=lambda r: r["best_score"])
        check = checks.get(best["best_check_id"])
        closest = None if check is None else ClosestCheck(
            check_id=check.check_id, name=check.name, score=round(float(best["best_score"]), 4),
            record_id=check.source_record_id)
        groups.append((mine[0]["id"], RequestGroup(
            key=_unique_key(ordered[0], taken),
            requests=[RequestText(text=t, times=counts[t]) for t in ordered],
            times=len(mine),
            sessions=list(dict.fromkeys(r["session_id"] for r in mine)),
            stages=list(dict.fromkeys(r["stage_id"] for r in mine)),
            closest=closest)))
    groups.sort(key=lambda pair: (-pair[1].times, pair[0]))
    return NoviceRequestsFile(
        case_id=lesson.case_id, lesson_id=lesson.lesson_id, lesson_version=lesson.version, sessions=sessions,
        created=datetime.now(UTC).isoformat(timespec="seconds"), group_threshold=threshold,
        groups=[g for _, g in groups])


def format_requests(data: NoviceRequestsFile) -> str:
    """A short plain-text listing of the groups, for the CLI."""
    total = sum(g.times for g in data.groups)
    head = (f"{len(data.groups)} group(s) of {total} 'not recorded' request(s) in {len(data.sessions)} "
            f"session(s) of {data.lesson_id} v{data.lesson_version} (case {data.case_id}; grouped at cosine "
            f">= {data.group_threshold:.2f})")
    lines = [head]
    for g in data.groups:
        near = f"closest: {g.closest.name} ({g.closest.record_id}, {g.closest.score:.2f})" if g.closest \
            else "closest: none"
        lines.append(f"  {g.key}: {g.times} time(s), {len(g.sessions)} session(s); {near}")
        lines += [f"      {r.times} x {r.text}" for r in g.requests]
    return "\n".join(lines)
