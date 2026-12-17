"""Read-only access to captured cases: the tutor's only way into capture data (C7).

The tutor imports this module and nothing else from `capture/`, and never opens
capture.db itself (tests/test_retrieval.py checks both). `CaptureReader` opens the
file with SQLite's mode=ro and `PRAGMA query_only`, so nothing done through it can
write. Every result is a frozen Pydantic view defined here, so the tutor depends on
this file's models and not on the store's internals.

The functions the spec names (`get_case_summary`, `get_timeline`,
`get_turning_points`, `get_linked_cases`, `search_records`, `list_cases`) and
`get_records` are methods of `CaptureReader`. RETRIEVAL.md documents each one.
"""

from __future__ import annotations

import json
from collections import Counter
from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import Literal

import numpy as np
from pydantic import BaseModel, ConfigDict, field_validator

from capture.schema import (
    CROSS_CASE_RELATIONS,
    NA,
    NONE,
    UNKNOWN,
    Confidence,
    GapState,
    InputKind,
    ItemType,
    RelationType,
    Source,
    Status,
    TargetKind,
)
from capture.store import _CURRENT_STATUS
from core.db import connect
from core.embeddings import Embedder, cosine, from_blob

__all__ = [
    # reader and errors
    "CaptureReader", "UnknownCaseError", "UnknownRecordError", "SearchUnavailableError",
    # views and filter
    "RecordView", "RelationView", "CaseSummaryView", "CaseInfo", "CaseLink", "SearchHit", "RecordFilter",
    # vocabulary, re-exported so the tutor never imports capture.schema
    "ItemType", "Source", "Confidence", "Status", "RelationType", "TargetKind", "InputKind", "UNKNOWN", "NONE", "NA",
]

# The reason Merge.confirm writes when an expert confirms an agent-inferred record (Q3).
_CONFIRMED_REASON = "confirmed by expert%"

_STATUS_REASON = """
    (SELECT se.reason FROM status_events se
     WHERE se.record_id = r.record_id ORDER BY se.event_id DESC LIMIT 1)
"""
_CONFIRMED = f"""
    EXISTS (SELECT 1 FROM status_events se
            WHERE se.record_id = r.record_id AND se.reason LIKE '{_CONFIRMED_REASON}')
"""
_RECORD_SELECT = f"""
    SELECT r.record_id, r.case_id, r.input_id, r.item_type, r.content, r.raw_value, r.event_time,
           r.recorded_time, r.sequence, r.source, r.confidence, r.context_tags, r.frame_before,
           r."trigger", r.frame_after, r.behavior_change,
           {_CURRENT_STATUS} AS status, {_STATUS_REASON} AS status_reason, {_CONFIRMED} AS confirmed_by_expert,
           (SELECT i.kind FROM inputs i WHERE i.input_id = r.input_id) AS input_kind
    FROM records r
"""
_GAP_STATE = """
    (SELECT ge.state FROM gap_events ge WHERE ge.gap_id = g.gap_id ORDER BY ge.event_id DESC LIMIT 1)
"""
_CHUNK = 500  # record IDs per IN (...) list


# ---------------------------------------------------------------------------
# Errors
# ---------------------------------------------------------------------------


class UnknownCaseError(LookupError):
    """No record or input in capture.db has this case_id."""


class UnknownRecordError(LookupError):
    """Some requested record IDs do not exist; `.record_ids` lists them."""

    def __init__(self, record_ids: list[str]):
        self.record_ids = record_ids
        super().__init__(f"unknown record IDs: {', '.join(record_ids)}")


class SearchUnavailableError(RuntimeError):
    """search_records needs an embedder of the same model the records were embedded with."""


# ---------------------------------------------------------------------------
# Views (what the tutor gets)
# ---------------------------------------------------------------------------


class _View(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class RelationView(_View):
    relation_id: str
    type: RelationType
    source_record_id: str
    target_id: str
    target_kind: TargetKind  # record, or (for `answers`) the question or gap it answers
    note: str


class RecordView(_View):
    """One record with its current status. Fields are the spec's record schema, plus:

    - `status_reason`: why the record has its current status, e.g. "restates R19 (pair checker: …)"
      or "near-duplicate of R23" for a disputed record, "initial" for one never changed.
    - `confirmed_by_expert`: an agent-inferred record the expert confirmed (its source stays
      agent_inferred, so show it as "agent_inferred · confirmed by expert").
    - `relations`: relations stored on this record (it is the source).
    - `referenced_by`: relations from other records that point at this one.
    - `input_kind`: the kind of the record's input (document, transcript, answer or agent_proposal), so
      a reader can tell what came from an answer to one follow-up question (P2).
    """

    record_id: str
    case_id: str
    input_id: str
    input_kind: InputKind
    item_type: ItemType
    content: str
    raw_value: str
    event_time: str
    recorded_time: str
    sequence: float
    source: Source
    confidence: Confidence
    status: Status
    status_reason: str
    confirmed_by_expert: bool
    context_tags: tuple[str, ...]
    frame_before: str
    trigger: str
    frame_after: str
    behavior_change: str
    relations: tuple[RelationView, ...]
    referenced_by: tuple[RelationView, ...]


class CaseSummaryView(_View):
    case_id: str
    version: int
    text: str
    cited_record_ids: tuple[str, ...]
    created_time: str


class CaseInfo(_View):
    """One case with basic completeness information (`list_cases`)."""

    case_id: str
    record_count: int
    input_count: int
    open_gaps: int  # a gap rule fired and no question has been asked yet
    asked_gaps: int  # asked, waiting for an answer
    answered_gaps: int
    has_turning_points: bool  # at least one active turning point (told, or confirmed by the expert)
    turning_point_count: int  # all turning points, any status
    needs_confirmation_count: int
    disputed_count: int
    summary_version: int  # 0: no summary yet
    last_input_time: str


class CaseLink(_View):
    """A similar_to / differs_from link between a turning point of this case and one of another.

    `direction` is "outgoing" when the link is stored on this case's turning point and
    "incoming" when it is stored on the other case's.
    """

    relation_id: str
    relation: RelationType
    direction: Literal["outgoing", "incoming"]
    record_id: str
    other_case_id: str
    other_record_id: str
    reason: str


class SearchHit(_View):
    record: RecordView
    score: float  # cosine similarity of the query and the record's embedding


class RecordFilter(BaseModel):
    """Optional filters; a field left as None does not filter. Values are checked against the
    vocabulary, so a misspelt type or status raises instead of silently matching nothing.
    `context_tags` matches a record that has any of the given tags."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    case_ids: tuple[str, ...] | None = None
    item_types: tuple[ItemType, ...] | None = None
    sources: tuple[Source, ...] | None = None
    statuses: tuple[Status, ...] | None = None
    confidences: tuple[Confidence, ...] | None = None
    context_tags: tuple[str, ...] | None = None

    @field_validator("*")
    @classmethod
    def _not_empty(cls, value):
        if value is not None and len(value) == 0:
            raise ValueError("an empty list would match nothing; use None for no filter")
        return value

    def matches(self, r: RecordView) -> bool:
        return ((self.case_ids is None or r.case_id in self.case_ids)
                and (self.item_types is None or r.item_type in self.item_types)
                and (self.sources is None or r.source in self.sources)
                and (self.statuses is None or r.status in self.statuses)
                and (self.confidences is None or r.confidence in self.confidences)
                and (self.context_tags is None or bool(set(self.context_tags) & set(r.context_tags))))


def _as_filter(filters: RecordFilter | Mapping | None) -> RecordFilter:
    if filters is None:
        return RecordFilter()
    if isinstance(filters, RecordFilter):
        return filters
    return RecordFilter.model_validate(dict(filters))


def _as_tuple(values: Iterable | None, name: str) -> tuple | None:
    if values is None:
        return None
    if isinstance(values, str):
        raise TypeError(f"{name} takes a list of values, not a single string")
    return tuple(values)


def _chunks(items: list[str]) -> Iterable[list[str]]:
    for start in range(0, len(items), _CHUNK):
        yield items[start:start + _CHUNK]


def _id_number(relation_id: str) -> int:
    return int(relation_id[1:]) if relation_id[1:].isdigit() else 0


# ---------------------------------------------------------------------------
# Reader
# ---------------------------------------------------------------------------


class CaptureReader:
    """Read-only view of a capture.db file.

    `embedder` is needed only for `search_records`. Give it the tutor's own call log:
    embedding the query is the only thing that may log anything, and it never logs here.
    """

    def __init__(self, path: str | Path, embedder: Embedder | None = None):
        p = Path(path)
        if not p.is_file():
            raise FileNotFoundError(f"no capture database at {p}")
        self._conn = connect(p, read_only=True)
        self._conn.execute("PRAGMA query_only = ON")
        tables = {r["name"] for r in self._conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
        missing = {"records", "relations", "status_events", "inputs", "gaps", "gap_events", "summaries"} - tables
        if missing:
            self._conn.close()
            raise ValueError(f"{p} is not a capture database (missing tables: {', '.join(sorted(missing))})")
        self._embedder = embedder

    def close(self) -> None:
        self._conn.close()

    def __enter__(self) -> "CaptureReader":
        return self

    def __exit__(self, *exc) -> None:
        self.close()

    # -- cases -----------------------------------------------------------------

    def _case_ids(self) -> list[str]:
        rows = self._conn.execute(
            "SELECT case_id FROM records UNION SELECT case_id FROM inputs ORDER BY case_id").fetchall()
        return [r["case_id"] for r in rows]

    def _check_case(self, case_id: str) -> None:
        row = self._conn.execute(
            "SELECT 1 FROM records WHERE case_id = ? UNION SELECT 1 FROM inputs WHERE case_id = ? LIMIT 1",
            (case_id, case_id)).fetchone()
        if row is None:
            raise UnknownCaseError(f"no case {case_id!r} in capture.db")

    def list_cases(self) -> list[CaseInfo]:
        """Every case, by case_id, with basic completeness information."""
        out = []
        for case_id in self._case_ids():
            records = self._load("r.case_id = ?", (case_id,), with_relations=False)
            statuses = Counter(r.status for r in records)
            turning_points = [r for r in records if r.item_type == ItemType.turning_point]
            gap_states = Counter(row["state"] for row in self._conn.execute(
                f"SELECT {_GAP_STATE} AS state FROM gaps g WHERE g.case_id = ?", (case_id,)))
            inputs = self._conn.execute(
                "SELECT COUNT(*) AS n, MAX(created_time) AS last FROM inputs WHERE case_id = ?", (case_id,)).fetchone()
            version = self._conn.execute(
                "SELECT MAX(version) AS v FROM summaries WHERE case_id = ?", (case_id,)).fetchone()["v"]
            out.append(CaseInfo(
                case_id=case_id,
                record_count=len(records),
                input_count=inputs["n"],
                open_gaps=gap_states[GapState.open.value],
                asked_gaps=gap_states[GapState.asked.value],
                answered_gaps=gap_states[GapState.answered.value],
                has_turning_points=any(r.status == Status.active for r in turning_points),
                turning_point_count=len(turning_points),
                needs_confirmation_count=statuses[Status.needs_confirmation],
                disputed_count=statuses[Status.disputed],
                summary_version=version or 0,
                last_input_time=inputs["last"] or NONE,
            ))
        return out

    def get_case_summary(self, case_id: str) -> CaseSummaryView | None:
        """The latest summary of a case, or None if the summarizer has not written one yet."""
        self._check_case(case_id)
        row = self._conn.execute(
            "SELECT * FROM summaries WHERE case_id = ? ORDER BY version DESC LIMIT 1", (case_id,)).fetchone()
        if row is None:
            return None
        return CaseSummaryView(case_id=row["case_id"], version=row["version"], text=row["text"],
                               cited_record_ids=tuple(json.loads(row["cited_record_ids"])),
                               created_time=row["created_time"])

    # -- records ---------------------------------------------------------------

    def get_timeline(
        self,
        case_id: str,
        item_types: Iterable[ItemType | str] | None = None,
        sources: Iterable[Source | str] | None = None,
        statuses: Iterable[Status | str] | None = None,
    ) -> list[RecordView]:
        """A case's records in timeline (sequence) order, every status unless `statuses` is given."""
        self._check_case(case_id)
        f = RecordFilter(item_types=_as_tuple(item_types, "item_types"), sources=_as_tuple(sources, "sources"),
                         statuses=_as_tuple(statuses, "statuses"))
        return [r for r in self._load("r.case_id = ?", (case_id,)) if f.matches(r)]

    def get_turning_points(self, case_id: str | None = None,
                           filters: RecordFilter | Mapping | None = None) -> list[RecordView]:
        """Turning points of one case, or of every case (by case_id, then sequence)."""
        f = _as_filter(filters)
        if f.item_types is not None:
            raise ValueError("get_turning_points only returns turning points; item_types does not apply")
        if case_id is not None and f.case_ids is not None:
            raise ValueError("give case_id or filters.case_ids, not both")
        case_ids = [case_id] if case_id is not None else list(f.case_ids or [])
        for c in case_ids:
            self._check_case(c)
        where, params = "r.item_type = ?", [ItemType.turning_point.value]
        if case_ids:
            where += f" AND r.case_id IN ({','.join('?' * len(case_ids))})"
            params += case_ids
        records = [r for r in self._load(where, tuple(params)) if f.matches(r)]
        return sorted(records, key=lambda r: (r.case_id, r.sequence))

    def get_records(self, record_ids: Iterable[str]) -> list[RecordView]:
        """These records, in the order asked. Raises UnknownRecordError if any ID does not exist."""
        ids = list(_as_tuple(record_ids, "record_ids") or ())
        found: dict[str, RecordView] = {}
        for chunk in _chunks(list(dict.fromkeys(ids))):
            for r in self._load(f"r.record_id IN ({','.join('?' * len(chunk))})", tuple(chunk)):
                found[r.record_id] = r
        missing = [i for i in dict.fromkeys(ids) if i not in found]
        if missing:
            raise UnknownRecordError(missing)
        return [found[i] for i in ids]

    def search_records(self, query: str, filters: RecordFilter | Mapping | None = None,
                       k: int = 10) -> list[SearchHit]:
        """The k records most similar to `query` (cosine over stored embeddings), best first."""
        if self._embedder is None:
            raise SearchUnavailableError("search_records needs a CaptureReader made with an embedder")
        if not query.strip():
            raise ValueError("query is blank")
        if k < 1:
            raise ValueError("k must be at least 1")
        f = _as_filter(filters)
        where, params = "1 = 1", []
        if f.case_ids is not None:
            for c in f.case_ids:
                self._check_case(c)
            where += f" AND r.case_id IN ({','.join('?' * len(f.case_ids))})"
            params += list(f.case_ids)
        candidates = [r for r in self._load(where, tuple(params)) if f.matches(r)]
        if not candidates:
            return []
        ids = [r.record_id for r in candidates]
        vectors: dict[str, np.ndarray] = {}
        models: set[str] = set()
        for chunk in _chunks(ids):
            for row in self._conn.execute(
                    f"SELECT record_id, embedding, embedding_model FROM records WHERE record_id IN "
                    f"({','.join('?' * len(chunk))})", tuple(chunk)):
                vectors[row["record_id"]] = from_blob(row["embedding"])
                models.add(row["embedding_model"])
        if models != {self._embedder.model_name}:
            raise SearchUnavailableError(
                f"records were embedded with {', '.join(sorted(models))}; the query embedder is "
                f"{self._embedder.model_name}, so their similarities would mean nothing")
        query_vector = self._embedder.embed([query], context={"purpose": "retrieval search"})[0]
        scores = cosine(query_vector, np.vstack([vectors[i] for i in ids]))
        order = sorted(range(len(ids)), key=lambda i: (-float(scores[i]), candidates[i].case_id,
                                                         candidates[i].sequence))
        return [SearchHit(record=candidates[i], score=float(scores[i])) for i in order[:k]]

    # -- links -----------------------------------------------------------------

    def get_linked_cases(self, case_id: str, relation: RelationType | str | None = None) -> list[CaseLink]:
        """similar_to / differs_from links between this case's turning points and other cases',
        in both directions, with the case linker's reason."""
        self._check_case(case_id)
        types = sorted(t.value for t in CROSS_CASE_RELATIONS)
        if relation is not None:
            rel = RelationType(relation)
            if rel not in CROSS_CASE_RELATIONS:
                raise ValueError(f"{rel.value} is not a cross-case relation ({', '.join(types)})")
            types = [rel.value]
        marks = ",".join("?" * len(types))
        rows = self._conn.execute(
            f"""SELECT rel.relation_id, rel.type, rel.note, s.record_id AS source_id, s.case_id AS source_case,
                       t.record_id AS target_id, t.case_id AS target_case
                FROM relations rel
                JOIN records s ON s.record_id = rel.source_record_id
                JOIN records t ON t.record_id = rel.target_id AND rel.target_kind = 'record'
                WHERE rel.type IN ({marks}) AND (s.case_id = ? OR t.case_id = ?) AND s.case_id <> t.case_id""",
            (*types, case_id, case_id)).fetchall()
        links = []
        for row in rows:
            outgoing = row["source_case"] == case_id
            links.append(CaseLink(
                relation_id=row["relation_id"], relation=RelationType(row["type"]),
                direction="outgoing" if outgoing else "incoming",
                record_id=row["source_id"] if outgoing else row["target_id"],
                other_case_id=row["target_case"] if outgoing else row["source_case"],
                other_record_id=row["target_id"] if outgoing else row["source_id"],
                reason=row["note"]))
        return sorted(links, key=lambda link: _id_number(link.relation_id))

    # -- loading ---------------------------------------------------------------

    def _load(self, where: str, params: tuple, with_relations: bool = True) -> list[RecordView]:
        rows = self._conn.execute(f"{_RECORD_SELECT} WHERE {where} ORDER BY r.sequence, r.rowid", params).fetchall()
        if not rows:
            return []
        ids = [row["record_id"] for row in rows]
        outgoing: dict[str, list[RelationView]] = {}
        incoming: dict[str, list[RelationView]] = {}
        if with_relations:
            for chunk in _chunks(ids):
                marks, in_chunk = ",".join("?" * len(chunk)), set(chunk)
                for rel_row in self._conn.execute(
                        f"""SELECT relation_id, type, source_record_id, target_id, target_kind, note FROM relations
                            WHERE source_record_id IN ({marks})
                               OR (target_kind = 'record' AND target_id IN ({marks}))""", (*chunk, *chunk)):
                    rel = RelationView(**dict(rel_row))
                    if rel.source_record_id in in_chunk:
                        outgoing.setdefault(rel.source_record_id, []).append(rel)
                    if rel.target_kind == TargetKind.record and rel.target_id in in_chunk:
                        incoming.setdefault(rel.target_id, []).append(rel)
        def in_id_order(rels: list[RelationView]) -> tuple[RelationView, ...]:
            return tuple(sorted(rels, key=lambda rel: _id_number(rel.relation_id)))

        out = []
        for row in rows:
            d = dict(row)
            d["context_tags"] = tuple(json.loads(d["context_tags"]))
            d["confirmed_by_expert"] = bool(d["confirmed_by_expert"])
            d["relations"] = in_id_order(outgoing.get(d["record_id"], []))
            d["referenced_by"] = in_id_order(incoming.get(d["record_id"], []))
            out.append(RecordView(**d))
        return out
