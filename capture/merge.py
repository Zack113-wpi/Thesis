"""Merge: the only writer of capture records.

LLM agents propose candidate records; Merge validates them, assigns IDs and
timeline positions, attaches relations, flags near-duplicates and writes
everything for one input in a single transaction. Every decision that changes
or rejects a proposal is written to `merge_log`.

Steps for one input:
 1. validate each candidate (no blanks, raw_value and turning-point rules, statuses)
 2. assign record IDs
 3. resolve relations and turning-point triggers; add automatic relations
    (answer -> question, cue -> turning point); drop and log bad ones
 4. embed
 5. place each record in the case timeline (float positions, no renumbering)
 6. compare with same-type records in the case; mark near-duplicates "disputed"
 7. write, then call `on_merged` (the summarizer, from C2 on)
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Callable, Iterable

import numpy as np
from pydantic import BaseModel, ValidationError

from capture.config import MergeConfig, Placement
from capture.schema import (
    CROSS_CASE_RELATIONS,
    NA,
    NONE,
    UNKNOWN,
    CandidateRecord,
    CandidateRelation,
    Gap,
    GapRule,
    InputKind,
    ItemType,
    RelationType,
    Source,
    Status,
    TargetKind,
)
from capture.store import CaptureStore
from core.db import now_iso
from core.embeddings import Embedder, cosine

_TEXT_FIELDS = ("content", "raw_value", "event_time", "frame_before", "trigger", "frame_after", "behavior_change")
_TP_TEXT_FIELDS = ("frame_before", "frame_after", "behavior_change")


class MergeResult(BaseModel):
    input_id: str
    case_id: str
    created: list[str]  # record IDs, in input order
    rejected: list[str]  # temp_ids of rejected candidates
    disputed: list[str]  # record IDs marked disputed as near-duplicates
    temp_ids: dict[str, str]  # temp_id -> record_id


@dataclass
class _Prepared:
    temp_id: str
    fields: dict
    relations: list[CandidateRelation]
    notes: list[str]
    record_id: str = ""
    sequence: float = 0.0
    placement: dict = field(default_factory=dict)


@dataclass
class _PlannedRelation:
    source: str
    type: RelationType
    target: str
    kind: TargetKind
    note: str


TimeSpan = tuple[datetime, datetime]


def parse_event_time(value: str) -> TimeSpan | None:
    """ISO date or date-time -> (start, end) in naive UTC; free text or "unknown" -> None.

    A bare date means "some time that day", so it spans the whole day; a date-time is a point.
    """
    text = value.strip()
    try:
        t = datetime.fromisoformat(text)
    except ValueError:
        return None
    if t.tzinfo is not None:
        t = t.astimezone(timezone.utc).replace(tzinfo=None)
    if len(text) == 10:  # YYYY-MM-DD
        return t, t + timedelta(days=1)
    return t, t


def is_after(item: TimeSpan, new: TimeSpan) -> bool:
    """True when `item` certainly happened after `new`. Overlapping spans (a bare date
    and a time on that day) are not ordered against each other; equal points aren't either."""
    return item[0] > new[0] and item[0] >= new[1]


def embedding_text(fields: dict) -> str:
    text = fields["content"]
    if fields["raw_value"] not in (NONE, NA):
        text += f" (raw: {fields['raw_value']})"
    return text


def _sentinel(value: str) -> str:
    """Normalise the case of explicit defaults ("Unknown" -> "unknown")."""
    low = value.lower()
    return low if low in (UNKNOWN, NONE, NA) else value


def validate_candidate(candidate: CandidateRecord | dict) -> tuple[_Prepared | None, dict]:
    """Apply the record rules to one candidate.

    Returns (prepared, {}) on success, possibly with coercion notes, or
    (None, details) when the candidate is rejected.
    """
    if isinstance(candidate, dict):
        try:
            candidate = CandidateRecord.model_validate(candidate)
        except ValidationError as exc:
            errors = [f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in exc.errors()]
            return None, {"reason": "invalid_structure", "errors": errors,
                          "temp_id": str(candidate.get("temp_id", NONE))}

    blanks = [f for f in ("temp_id",) + _TEXT_FIELDS if not getattr(candidate, f).strip()]
    if any(not tag.strip() for tag in candidate.context_tags):
        blanks.append("context_tags")
    if blanks:
        return None, {"reason": "blank_field", "fields": blanks, "temp_id": candidate.temp_id or NONE}

    fields = {
        "item_type": candidate.item_type.value,
        "source": candidate.source.value,
        "confidence": candidate.confidence.value,
        "status": candidate.status.value,
        "context_tags": [t.strip() for t in candidate.context_tags],
        **{f: _sentinel(getattr(candidate, f).strip()) for f in _TEXT_FIELDS},
    }
    notes: list[str] = []
    item_type = candidate.item_type

    # raw_value: observations carry the reading (or "none"); other types carry "n/a".
    if item_type == ItemType.observation:
        if fields["raw_value"] == NA:
            fields["raw_value"] = NONE
            notes.append("raw_value 'n/a' on an observation set to 'none'")
    elif fields["raw_value"] != NA:
        notes.append(f"raw_value {fields['raw_value']!r} on a {item_type.value} set to 'n/a'")
        fields["raw_value"] = NA

    # Turning-point fields: required for turning points, "n/a" for everything else.
    if item_type == ItemType.turning_point:
        for f in _TP_TEXT_FIELDS + ("trigger",):
            if fields[f] == NA:
                fields[f] = UNKNOWN
                notes.append(f"{f} 'n/a' on a turning point set to 'unknown'")
    else:
        for f in _TP_TEXT_FIELDS + ("trigger",):
            if fields[f] != NA:
                notes.append(f"{f} {fields[f]!r} on a {item_type.value} set to 'n/a'")
                fields[f] = NA

    # Statuses: agent-inferred records wait for the expert; a new record cannot already be revised.
    if candidate.source == Source.agent_inferred and fields["status"] != Status.needs_confirmation:
        notes.append(f"agent_inferred record status {fields['status']!r} set to 'needs_confirmation'")
        fields["status"] = Status.needs_confirmation.value
    elif fields["status"] == Status.revised:
        notes.append("status 'revised' on a new record set to 'active'")
        fields["status"] = Status.active.value

    return _Prepared(temp_id=candidate.temp_id.strip(), fields=fields,
                     relations=list(candidate.relations), notes=notes), {}


class _Timeline:
    """In-memory copy of a case timeline used while placing one batch."""

    def __init__(self, rows: list[dict], step: float):
        self.step = step
        self.items = [
            {"record_id": r["record_id"], "sequence": r["sequence"], "item_type": r["item_type"],
             "time": parse_event_time(r["event_time"])}
            for r in rows
        ]

    def _index(self, record_id: str) -> int:
        for i, item in enumerate(self.items):
            if item["record_id"] == record_id:
                return i
        raise KeyError(record_id)

    def has(self, record_id: str) -> bool:
        return any(item["record_id"] == record_id for item in self.items)

    def sequence_of(self, record_id: str) -> float:
        return self.items[self._index(record_id)]["sequence"]

    def end(self) -> tuple[float, str, str]:
        if not self.items:
            return self.step, NONE, NONE
        last = self.items[-1]
        return last["sequence"] + self.step, last["record_id"], NONE

    def before(self, record_id: str) -> tuple[float, str, str]:
        i = self._index(record_id)
        upper = self.items[i]["sequence"]
        if i == 0:
            return upper - self.step, NONE, record_id
        prev = self.items[i - 1]
        return (prev["sequence"] + upper) / 2, prev["record_id"], record_id

    def after(self, record_id: str) -> tuple[float, str, str]:
        i = self._index(record_id)
        lower = self.items[i]["sequence"]
        if i == len(self.items) - 1:
            return lower + self.step, record_id, NONE
        nxt = self.items[i + 1]
        return (lower + nxt["sequence"]) / 2, record_id, nxt["record_id"]

    def first_later_than(self, t: TimeSpan) -> str | None:
        for item in self.items:
            if item["time"] is not None and is_after(item["time"], t):
                return item["record_id"]
        return None

    def opening_block_end(self, opening_types: set[str]) -> str | None:
        """Record ID of the last record in the leading run of opening-type records."""
        last = None
        for item in self.items:
            if item["item_type"] not in opening_types:
                break
            last = item["record_id"]
        return last

    def first_id(self) -> str | None:
        return self.items[0]["record_id"] if self.items else None

    def insert(self, record_id: str, sequence: float, item_type: str, time: TimeSpan | None) -> None:
        self.items.append({"record_id": record_id, "sequence": sequence, "item_type": item_type, "time": time})
        self.items.sort(key=lambda item: item["sequence"])


class Merge:
    def __init__(
        self,
        store: CaptureStore,
        embedder: Embedder,
        config: MergeConfig,
        on_merged: Callable[[str, str], None] | None = None,
    ):
        self.store = store
        self.embedder = embedder
        self.config = config
        self.on_merged = on_merged

    # -- public --------------------------------------------------------------

    def merge(self, input_id: str, candidates: Iterable[CandidateRecord | dict],
              source_call_ids: list[int] | None = None) -> MergeResult:
        """Validate, place and write one batch of candidates from one input. `source_call_ids` are
        the LLM calls that proposed them (every attempt); they go into each "created" log entry."""
        inp = self.store.get_input(input_id)
        if inp is None:
            raise ValueError(f"unknown input {input_id!r}")
        case_id = inp.case_id
        gap = self._answer_gap(inp.kind, inp.question_id)
        logs: list[tuple[str, str, dict]] = []  # (record_id, decision, details)

        prepared: list[_Prepared] = []
        rejected: list[str] = []
        seen: set[str] = set()
        for index, cand in enumerate(candidates):
            p, details = validate_candidate(cand)
            if p is not None and p.temp_id in seen:
                p, details = None, {"reason": "duplicate_temp_id", "temp_id": p.temp_id}
            if p is None:
                rejected.append(details.get("temp_id", NONE))
                logs.append((NONE, "rejected", {"index": index, **details}))
                continue
            seen.add(p.temp_id)
            prepared.append(p)

        if inp.kind == InputKind.agent_proposal:
            prepared = self._reject_bad_proposed_triggers(prepared, case_id, rejected, logs)

        disputed: list[str] = []
        with self.store.transaction():
            for p in prepared:
                p.record_id = self.store.next_id("R")
            temp_map = {p.temp_id: p.record_id for p in prepared}
            batch_types = {p.record_id: p.fields["item_type"] for p in prepared}

            relations = self._resolve_relations(prepared, temp_map, batch_types, case_id, inp.kind,
                                                inp.question_id, logs)
            vectors = (self.embedder.embed([embedding_text(p.fields) for p in prepared],
                                           context={"case_id": case_id, "input_id": input_id})
                       if prepared else None)
            self._place(prepared, case_id, gap, logs)
            recorded = now_iso()

            for p, vec in zip(prepared, vectors if vectors is not None else []):
                row = {**p.fields, "record_id": p.record_id, "case_id": case_id, "input_id": input_id,
                       "recorded_time": recorded, "sequence": p.sequence}
                self.store.insert_record(row, vec, self.embedder.model_name)
                self.store.add_status_event(p.record_id, Status(p.fields["status"]), "initial", input_id)
                created = {"temp_id": p.temp_id, "item_type": p.fields["item_type"], "status": p.fields["status"]}
                if source_call_ids:
                    created["llm_call_ids"] = list(source_call_ids)
                logs.append((p.record_id, "created", created))
                if p.notes:
                    logs.append((p.record_id, "coerced", {"notes": p.notes}))
                logs.append((p.record_id, "placed", p.placement))

            for rel in relations:
                rel_id = self.store.insert_relation(rel.source, rel.type, rel.target, rel.kind, rel.note, input_id)
                if rel.type == RelationType.revises:
                    self.store.add_status_event(rel.target, Status.revised, f"revised by {rel.source}", input_id)
                    logs.append((rel.target, "status_changed",
                                 {"status": Status.revised.value, "by": rel.source, "relation_id": rel_id}))

            if prepared:
                disputed = self._flag_duplicates(prepared, vectors, relations, case_id, input_id, logs)

            for record_id, decision, details in logs:
                self.store.log_merge(input_id, record_id, decision, details)

        if prepared and self.on_merged is not None:
            self.on_merged(case_id, input_id)
        return MergeResult(input_id=input_id, case_id=case_id, created=[p.record_id for p in prepared],
                           rejected=rejected, disputed=disputed, temp_ids=temp_map)

    def apply_pair_checks(self, input_id: str, checks: Iterable) -> dict[str, list[str]]:
        """Apply the pair checker's verdicts on one input's records (Q16); log every verdict.

        - same:        the new record -> disputed, "restates <earlier>" (unless it is already disputed or revised)
        - contradicts: a `contradicts` link from the new record to the earlier one (unless one exists)
        - different / failed: logged only
        Returns {"disputed": [...record IDs], "contradicts": [...relation IDs]}.
        """
        out: dict[str, list[str]] = {"disputed": [], "contradicts": []}
        with self.store.transaction():
            for c in checks:
                details = {"earlier": c.earlier_id, "similarity": round(c.similarity, 4), "note": c.note,
                           "llm_call_id": c.llm_call_id}
                record = self.store.get_record(c.new_id)
                if record is None or record.input_id != input_id:
                    details["dropped"] = "not a record of this input"
                    self.store.log_merge(input_id, c.new_id, "pair_check_dropped", details)
                    continue
                if c.verdict == "same":
                    if record.status in (Status.disputed, Status.revised):
                        details["dropped"] = f"record is already {record.status.value}"
                        self.store.log_merge(input_id, c.new_id, "pair_check_dropped", details)
                        continue
                    self.store.add_status_event(c.new_id, Status.disputed,
                                                f"restates {c.earlier_id} (pair checker: {c.note})", input_id)
                    out["disputed"].append(c.new_id)
                elif c.verdict == "contradicts":
                    existing = [r for r in self.store.get_relations(source_ids=[c.new_id])
                                if r.type == RelationType.contradicts and r.target_id == c.earlier_id]
                    if existing:
                        details["dropped"] = f"already linked by {existing[0].relation_id}"
                        self.store.log_merge(input_id, c.new_id, "pair_check_dropped", details)
                        continue
                    rel_id = self.store.insert_relation(c.new_id, RelationType.contradicts, c.earlier_id,
                                                        TargetKind.record, f"pair checker: {c.note}", input_id)
                    details["relation_id"] = rel_id
                    out["contradicts"].append(rel_id)
                self.store.log_merge(input_id, c.new_id, f"pair_{c.verdict}", details)
        return out

    def confirm(self, input_id: str, confirmations: Iterable) -> list[dict]:
        """Apply the expert's verdicts on inferred records from one answer (Q3).

        Only an answer to a needs_confirmation question can confirm, and only the records that
        question asked about, while they are still needs_confirmation:
        - confirmed: status -> active (the source stays agent_inferred, so the provenance shows)
        - rejected:  status -> disputed
        - corrected: a record from this answer must `revises` it (Merge then set it to revised)
        Every verdict is logged; ones that fail a check are dropped. Returns the log entries.
        """
        inp = self.store.get_input(input_id)
        if inp is None:
            raise ValueError(f"unknown input {input_id!r}")
        gap = self._answer_gap(inp.kind, inp.question_id)
        revised_by_answer = {r.target_id for r in self.store.get_relations()
                             if r.input_id == input_id and r.type == RelationType.revises}
        outcomes: list[dict] = []
        seen: set[str] = set()
        with self.store.transaction():
            for c in confirmations:
                record_id, verdict, note = c.record_id.strip(), c.verdict, c.note.strip()
                record = self.store.get_record(record_id)
                entry = {"record_id": record_id, "verdict": verdict, "note": note or NONE}
                if gap is None or gap.rule != GapRule.needs_confirmation:
                    entry["dropped"] = "the question was not a confirmation question"
                elif record_id not in gap.record_ids:
                    entry["dropped"] = "not a record the question asked about"
                elif record_id in seen:
                    entry["dropped"] = "second verdict on the same record"
                elif verdict == "corrected":
                    if record_id in revised_by_answer:
                        entry["applied"] = "revised by a record from this answer"
                    else:
                        entry["dropped"] = "corrected, but no record from this answer revises it"
                elif record is None or record.status != Status.needs_confirmation:
                    entry["dropped"] = f"record is {record.status.value if record else 'missing'}, " \
                                       "not needs_confirmation"
                else:
                    status, word = (Status.active, "confirmed") if verdict == "confirmed" else \
                        (Status.disputed, "rejected")
                    reason = f"{word} by expert in {input_id}" + (f": {note}" if note else "")
                    self.store.add_status_event(record_id, status, reason, input_id)
                    entry["applied"] = f"status -> {status.value}"
                seen.add(record_id)
                decision = "confirmation_dropped" if "dropped" in entry else f"expert_{verdict}"
                self.store.log_merge(input_id, record_id or NONE, decision, entry)
                outcomes.append({"decision": decision, **entry})
        return outcomes

    # -- steps ---------------------------------------------------------------

    def _reject_bad_proposed_triggers(self, prepared: list[_Prepared], case_id: str, rejected: list[str],
                                      logs: list) -> list[_Prepared]:
        """A specialist's turning point must name a cue in this case as its trigger (an existing
        record ID, or a cue's temp_id in the same batch). Otherwise it is rejected, not stored with
        an unknown trigger: the trigger is the substance of the proposal."""
        batch_cues = {p.temp_id for p in prepared if p.fields["item_type"] == ItemType.cue}
        kept = []
        for p in prepared:
            if p.fields["item_type"] == ItemType.turning_point and p.fields["trigger"] not in batch_cues:
                given = p.fields["trigger"]
                brief = self.store.record_brief(given)
                problem = ("no trigger given" if given == UNKNOWN else
                           "not found" if brief is None else
                           "in another case" if brief["case_id"] != case_id else
                           f"is a {brief['item_type']}, not a cue" if brief["item_type"] != ItemType.cue else None)
                if problem:
                    rejected.append(p.temp_id)
                    logs.append((NONE, "rejected", {"reason": "trigger_not_a_cue", "temp_id": p.temp_id,
                                                    "trigger": given, "detail": problem}))
                    continue
            kept.append(p)
        return kept

    def _answer_gap(self, kind: InputKind, question_id: str) -> Gap | None:
        if kind != InputKind.answer:
            return None
        question = self.store.get_question(question_id)
        return self.store.get_gap(question.gap_id) if question else None

    def _resolve_relations(
        self,
        prepared: list[_Prepared],
        temp_map: dict[str, str],
        batch_types: dict[str, str],
        case_id: str,
        kind: InputKind,
        question_id: str,
        logs: list,
    ) -> list[_PlannedRelation]:
        planned: list[_PlannedRelation] = []
        keys: set[tuple[str, str, str]] = set()

        def add(rel: _PlannedRelation, auto: str | None = None) -> None:
            key = (rel.source, rel.type.value, rel.target)
            if key in keys:
                return
            keys.add(key)
            planned.append(rel)
            if auto:
                logs.append((rel.source, "relation_added",
                             {"type": rel.type.value, "target": rel.target, "reason": auto}))

        def lookup(ref: str) -> tuple[str, str, str] | None:
            """(record_id, case_id, item_type) for a temp_id or an existing record ID."""
            if ref in temp_map:
                rid = temp_map[ref]
                return rid, case_id, batch_types[rid]
            brief = self.store.record_brief(ref)
            return (ref, brief["case_id"], brief["item_type"]) if brief else None

        def drop(source: str, rel: CandidateRelation, reason: str) -> None:
            logs.append((source, "relation_dropped",
                         {"type": rel.type.value, "target": rel.target, "reason": reason}))

        for p in prepared:
            # Turning-point trigger: must resolve to a cue in this case, else "unknown".
            if p.fields["item_type"] == ItemType.turning_point and p.fields["trigger"] != UNKNOWN:
                given = p.fields["trigger"]
                found = lookup(given)
                if found and found[1] == case_id and found[2] == ItemType.cue:
                    p.fields["trigger"] = found[0]
                    add(_PlannedRelation(found[0], RelationType.triggered, p.record_id, TargetKind.record,
                                         "trigger of this turning point"), auto="turning-point trigger")
                else:
                    p.fields["trigger"] = UNKNOWN
                    reason = "not found" if not found else ("other case" if found[1] != case_id else
                                                            f"is a {found[2]}, not a cue")
                    logs.append((p.record_id, "trigger_unresolved", {"given": given, "reason": reason}))

            for rel in p.relations:
                target, note = rel.target.strip(), rel.note.strip()
                if not target or not note:
                    drop(p.record_id, rel, "blank target or note")
                    continue
                if rel.type == RelationType.answers:
                    kind_found = self._question_or_gap(target, case_id)
                    if kind_found is None:
                        drop(p.record_id, rel, "answers target is not a question or gap in this case")
                    else:
                        add(_PlannedRelation(p.record_id, rel.type, target, kind_found, note))
                    continue
                found = lookup(target)
                if found is None:
                    drop(p.record_id, rel, "target not found")
                    continue
                target_id, target_case, target_type = found
                if target_id == p.record_id:
                    drop(p.record_id, rel, "relation to itself")
                elif rel.type in CROSS_CASE_RELATIONS and target_case == case_id:
                    drop(p.record_id, rel, f"{rel.type.value} must point to another case")
                elif rel.type not in CROSS_CASE_RELATIONS and target_case != case_id:
                    drop(p.record_id, rel, f"{rel.type.value} must stay within the case")
                elif rel.type == RelationType.triggered and not (
                    p.fields["item_type"] == ItemType.cue and target_type == ItemType.turning_point
                ):
                    drop(p.record_id, rel, "triggered must go from a cue to a turning point")
                else:
                    add(_PlannedRelation(p.record_id, rel.type, target_id, TargetKind.record, note))

            if kind == InputKind.answer:
                add(_PlannedRelation(p.record_id, RelationType.answers, question_id, TargetKind.question,
                                     f"answer to {question_id}"), auto="answer input")
        return planned

    def _question_or_gap(self, ref: str, case_id: str) -> TargetKind | None:
        q = self.store.get_question(ref)
        if q and q.case_id == case_id:
            return TargetKind.question
        g = self.store.get_gap(ref)
        if g and g.case_id == case_id:
            return TargetKind.gap
        return None

    def _place(self, prepared: list[_Prepared], case_id: str, gap: Gap | None, logs: list) -> None:
        cfg = self.config
        timeline = _Timeline(self.store.timeline(case_id), cfg.sequence_step)
        placement = cfg.answer_placement[gap.rule] if gap else None
        after_anchor: dict[str, str] = {}  # keeps batch order when several records go after one anchor

        for p in prepared:
            t = parse_event_time(p.fields["event_time"])
            item_type = p.fields["item_type"]
            if t is not None:
                later = timeline.first_later_than(t)
                seq, lo, hi = timeline.before(later) if later else timeline.end()
                rule = "event_time"
            elif gap is not None and placement == Placement.by_section:
                if item_type in cfg.early_section_types:
                    anchor = after_anchor.get("section") or timeline.opening_block_end(
                        {x.value for x in cfg.opening_item_types})
                    if anchor:
                        seq, lo, hi = timeline.after(anchor)
                    elif timeline.first_id():
                        seq, lo, hi = timeline.before(timeline.first_id())
                    else:
                        seq, lo, hi = timeline.end()
                    after_anchor["section"] = p.record_id
                    rule = f"answer to {gap.rule.value}: after the opening records"
                else:
                    seq, lo, hi = timeline.end()
                    rule = f"answer to {gap.rule.value}: end of case"
            elif gap is not None and timeline.has(gap.target_record_id):
                target = gap.target_record_id
                if placement == Placement.before_target:
                    seq, lo, hi = timeline.before(target)
                    rule = f"answer to {gap.rule.value}: before {target}"
                else:
                    seq, lo, hi = timeline.after(after_anchor.get("target", target))
                    after_anchor["target"] = p.record_id
                    rule = f"answer to {gap.rule.value}: after {target}"
            elif gap is not None:
                seq, lo, hi = timeline.end()
                rule = f"answer to {gap.rule.value}: target {gap.target_record_id} not in case, end of case"
            elif item_type == ItemType.turning_point and timeline.has(p.fields["trigger"]):
                cue = p.fields["trigger"]
                seq, lo, hi = timeline.after(after_anchor.get(f"tp:{cue}", cue))
                after_anchor[f"tp:{cue}"] = p.record_id
                rule = f"turning point: after its trigger {cue}"
            else:
                seq, lo, hi = timeline.end()
                rule = "input order"

            p.sequence = seq
            p.placement = {"sequence": seq, "rule": rule, "after": lo, "before": hi}
            if lo != NONE and hi != NONE:
                room = seq - timeline.sequence_of(lo)
                if room < cfg.min_sequence_gap:
                    logs.append((p.record_id, "sequence_tight", {"room": room}))
            timeline.insert(p.record_id, seq, item_type, t)

    def _flag_duplicates(
        self,
        prepared: list[_Prepared],
        vectors: np.ndarray,
        relations: list[_PlannedRelation],
        case_id: str,
        input_id: str,
        logs: list,
    ) -> list[str]:
        """Mark a new record "disputed" when it is too similar to an earlier record of the same
        type in the same case (Q1: only the new one). A `revises` link explains the similarity."""
        # New records only have relations planned in this batch, so those are all we need.
        linked = {(r.source, r.target) for r in relations if r.type == RelationType.revises}
        new_ids = {p.record_id for p in prepared}
        cache: dict[str, tuple[list[str], np.ndarray]] = {}
        disputed: list[str] = []

        for i, p in enumerate(prepared):
            item_type = p.fields["item_type"]
            if item_type not in cache:
                ids, mat = self.store.get_embeddings(case_id, item_type)
                # Only records that existed before this input, plus earlier records in this batch.
                keep = [k for k, rid in enumerate(ids) if rid not in new_ids]
                cache[item_type] = ([ids[k] for k in keep], mat[keep] if keep else np.zeros((0, 0)))
            ids, mat = cache[item_type]
            earlier_batch = [(q.record_id, vectors[j]) for j, q in enumerate(prepared[:i])
                             if q.fields["item_type"] == item_type]
            all_ids = ids + [rid for rid, _ in earlier_batch]
            if not all_ids:
                continue
            parts = ([mat] if ids else []) + ([np.vstack([v for _, v in earlier_batch])] if earlier_batch else [])
            scores = cosine(vectors[i], np.vstack(parts))
            best = int(np.argmax(scores))
            score, other = float(scores[best]), all_ids[best]
            if score < self.config.duplicate_threshold:
                continue
            if (p.record_id, other) in linked or (other, p.record_id) in linked:
                logs.append((p.record_id, "similarity_explained",
                             {"similar_to": other, "similarity": round(score, 4), "by": "revises"}))
                continue
            self.store.add_status_event(p.record_id, Status.disputed, f"near-duplicate of {other}", input_id)
            logs.append((p.record_id, "disputed", {"similar_to": other, "similarity": round(score, 4),
                                                   "threshold": self.config.duplicate_threshold}))
            disputed.append(p.record_id)
        return disputed
