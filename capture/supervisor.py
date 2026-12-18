"""Supervisor (code, no LLM).

Two jobs:
1. Run the nine gap rules over a case and keep each gap's state
   (open -> asked -> answered). Answered gaps are never re-opened or re-asked.
2. Build each specialist's context by filtering records by type and order,
   never by judging what an individual record says, and render it as
   numbered readable text.

The rules read only structure: item types, statuses, relations, event times,
inputs and timeline order. The agreed readings (PLAN.md §5, Q4/Q5) are:
- missing_cue: a decision or action with no *earlier* cue or observation
  linked to it by `led_to` or `supports`.
- timeline_gap: event_time "unknown", or neighbouring records with the same
  ISO event_time that came from different inputs (free-text times are not
  compared). Records of the background types in `gaps.timeline_gap_skip_types`
  are left out (Q17).
- missing_frame (Q45, the eighth rule, added at T8): a decision with no earlier
  hypothesis still standing when it was made. A hypothesis stops standing once a
  record earlier than the decision rules it out, contradicts it or revises it, or
  once its status is `revised`. Disputed hypotheses (restatements) don't count.
- novice_request (Q51 a, the ninth rule, added at P4): one gap per group in the case's
  `novice_requests` inputs (core.handoff), the requests novices made that the lesson had no check for.
  The gap targets the record behind the closest check, so the answer is placed next to it. A group
  whose key an earlier file already had is the same gap, so a request group is asked once.
  This rule reads inputs as well as records; the other eight read records only.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Iterable

import numpy as np

from capture.config import CaptureConfig, GapsConfig
from capture.merge import parse_event_time
from capture.schema import (
    NONE,
    UNKNOWN,
    Gap,
    GapRule,
    GapState,
    InputKind,
    ItemType,
    Record,
    RelationType,
    Status,
)
from capture.store import CaptureStore
from core.embeddings import Embedder, cosine
from core.handoff import NoviceRequestsFile
from core.render import render_record

# Item types the turning-point detector sees (spec: "hypotheses, decisions, cues,
# actions, observations and evidence in event order").
TURNING_POINT_TYPES = (ItemType.hypothesis, ItemType.decision, ItemType.cue, ItemType.action,
                       ItemType.observation, ItemType.evidence)
MISSING_SECTIONS = (ItemType.constraint, ItemType.resolution_criterion, ItemType.reflection)
_REASON_RELATIONS = {RelationType.led_to, RelationType.supports}
_TEST_RELATIONS = {RelationType.supports, RelationType.contradicts, RelationType.rules_out}
_DROP_RELATIONS = {RelationType.rules_out, RelationType.contradicts, RelationType.revises}


@dataclass(frozen=True)
class GapFinding:
    rule: GapRule
    record_ids: tuple[str, ...]
    target_record_id: str  # the record answers are placed next to; "none" for missing_section
    description: str
    key: str = ""  # distinguishes findings without records (missing_section)

    @property
    def fingerprint(self) -> str:
        return f"{self.rule.value}:{','.join(self.record_ids)}{':' + self.key if self.key else ''}"


@dataclass
class GapUpdate:
    opened: list[str] = field(default_factory=list)  # new gap IDs
    resolved: list[str] = field(default_factory=list)  # open/asked gaps whose rule stopped firing
    still_firing: list[str] = field(default_factory=list)


@dataclass
class SpecialistContext:
    summary: str
    records: list[Record]
    text: str  # what the specialist's prompt receives


def _snippet(record: Record, limit: int = 80) -> str:
    text = record.content.strip()
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def _label(record: Record) -> str:
    return f"{record.item_type.value.replace('_', ' ')} {record.record_id} ({_snippet(record)!r})"


# ---------------------------------------------------------------------------
# Gap rules: each takes the case's records in timeline order and returns findings
# ---------------------------------------------------------------------------


def _incoming(records: list[Record]) -> dict[str, list[tuple[Record, RelationType]]]:
    """target record ID -> [(source record, relation type)] within the case."""
    index: dict[str, list[tuple[Record, RelationType]]] = {}
    for r in records:
        for rel in r.relations:
            index.setdefault(rel.target_id, []).append((r, rel.type))
    return index


def rule_missing_cue(records: list[Record]) -> list[GapFinding]:
    incoming = _incoming(records)
    position = {r.record_id: i for i, r in enumerate(records)}
    findings = []
    for r in records:
        if r.item_type not in (ItemType.decision, ItemType.action):
            continue
        linked = [src for src, typ in incoming.get(r.record_id, [])
                  if typ in _REASON_RELATIONS and src.item_type in (ItemType.cue, ItemType.observation)
                  and position[src.record_id] < position[r.record_id]]
        if not linked:
            findings.append(GapFinding(GapRule.missing_cue, (r.record_id,), r.record_id,
                                       f"No earlier cue or observation is linked as the reason for {_label(r)}."))
    return findings


def rule_untested_hypothesis(records: list[Record]) -> list[GapFinding]:
    incoming = _incoming(records)
    return [
        GapFinding(GapRule.untested_hypothesis, (r.record_id,), r.record_id,
                   f"Nothing supports, contradicts or rules out {_label(r)}.")
        for r in records
        if r.item_type == ItemType.hypothesis
        and not any(typ in _TEST_RELATIONS for _, typ in incoming.get(r.record_id, []))
    ]


def rule_no_alternatives(records: list[Record]) -> list[GapFinding]:
    involved = set()
    for r in records:
        for rel in r.relations:
            if rel.type == RelationType.alternative_to:
                involved.update({r.record_id, rel.target_id})
    return [
        GapFinding(GapRule.no_alternatives, (r.record_id,), r.record_id,
                   f"No alternative is recorded for {_label(r)}.")
        for r in records
        if r.item_type == ItemType.decision and r.record_id not in involved
    ]


def _same_time(a: str, b: str) -> bool:
    """Same ISO date or date-time, however written. Free-text times are never compared (Q5)."""
    ta, tb = parse_event_time(a), parse_event_time(b)
    return ta is not None and ta == tb


def rule_timeline_gap(records: list[Record], skip_types: Iterable[ItemType] = ()) -> list[GapFinding]:
    skip = set(skip_types)
    records = [r for r in records if r.item_type not in skip]
    findings = [
        GapFinding(GapRule.timeline_gap, (r.record_id,), r.record_id, f"When {_label(r)} happened is unknown.")
        for r in records if r.event_time == UNKNOWN
    ]
    # Neighbouring records (in timeline order, among those sharing an ISO time) from different inputs.
    timed = [r for r in records if parse_event_time(r.event_time) is not None]
    groups: list[list[Record]] = []
    for r in timed:
        for group in groups:
            if _same_time(group[0].event_time, r.event_time):
                group.append(r)
                break
        else:
            groups.append([r])
    for group in groups:
        for a, b in zip(group, group[1:]):
            if a.input_id != b.input_id:
                findings.append(GapFinding(
                    GapRule.timeline_gap, (a.record_id, b.record_id), b.record_id,
                    f"{_label(a)} and {_label(b)} both happened at {a.event_time!r} (from different inputs); "
                    "their order is not known."))
    return findings


def rule_unstated_confidence(records: list[Record]) -> list[GapFinding]:
    return [
        GapFinding(GapRule.unstated_confidence, (r.record_id,), r.record_id,
                   f"The expert's confidence in {_label(r)} is not stated.")
        for r in records
        if r.item_type in (ItemType.hypothesis, ItemType.evidence) and r.confidence == "unstated"
    ]


def rule_missing_section(records: list[Record]) -> list[GapFinding]:
    if not records:
        return []
    present = {r.item_type for r in records}
    return [
        GapFinding(GapRule.missing_section, (), NONE,
                   f"The case has no {section.value.replace('_', ' ')} record.", key=section.value)
        for section in MISSING_SECTIONS if section not in present
    ]


def rule_needs_confirmation(records: list[Record]) -> list[GapFinding]:
    return [
        GapFinding(GapRule.needs_confirmation, (r.record_id,), r.record_id,
                   f"{_label(r)} has not been confirmed by the expert ({r.source.value}).")
        for r in records if r.status == Status.needs_confirmation
    ]


def rule_missing_frame(records: list[Record]) -> list[GapFinding]:
    """Q45: a decision made when no earlier hypothesis was still standing."""
    position = {r.record_id: i for i, r in enumerate(records)}
    dropped_at: dict[str, int] = {}  # hypothesis ID -> position of the first record that dropped it
    for r in records:
        for rel in r.relations:
            if rel.type in _DROP_RELATIONS:
                dropped_at[rel.target_id] = min(dropped_at.get(rel.target_id, len(records)), position[r.record_id])
    findings = []
    for d in records:
        if d.item_type != ItemType.decision:
            continue
        at = position[d.record_id]
        standing = [h for h in records[:at]
                    if h.item_type == ItemType.hypothesis and h.status not in (Status.revised, Status.disputed)
                    and dropped_at.get(h.record_id, len(records)) >= at]
        if not standing:
            findings.append(GapFinding(
                GapRule.missing_frame, (d.record_id,), d.record_id,
                f"No hypothesis was still standing when {_label(d)} was made; what the expert then thought "
                "was going on is not recorded."))
    return findings


def _quoted(group, limit: int = 6) -> str:
    shown = [f"\"{r.text}\"" + (f" ({r.times} times)" if r.times > 1 else "") for r in group.requests[:limit]]
    more = len(group.requests) - limit
    return "; ".join(shown) + (f"; and {more} more" if more > 0 else "")


def rule_novice_request(records: list[Record], requests: list[NoviceRequestsFile]) -> list[GapFinding]:
    """Q51 (a): one finding per request group, files in input order; a key seen in an earlier file is
    not repeated (its gap already exists, whatever state it is in)."""
    in_case = {r.record_id for r in records if r.status != Status.disputed}  # a disputed target would drop the gap
    seen: set[str] = set()
    findings = []
    for data in requests:
        for g in data.groups:
            if g.key in seen:
                continue
            seen.add(g.key)
            target = g.closest.record_id if g.closest and g.closest.record_id in in_case else NONE
            closest = (f" The closest thing the lesson offers is the check \"{g.closest.name}\", from {target}."
                       if target != NONE else " The lesson offers nothing close to it.")
            findings.append(GapFinding(
                GapRule.novice_request, (target,) if target != NONE else (), target,
                f"Novices working through this case asked for something the case does not record, "
                f"{g.times} time(s) in {len(g.sessions)} session(s): {_quoted(g)}.{closest}",
                key=g.key))
    return findings


def find_gaps(records: list[Record], config: GapsConfig | None = None,
              requests: list[NoviceRequestsFile] | None = None) -> list[GapFinding]:
    """All gap findings for a case's records (in timeline order), rule by rule. `requests` are the
    case's novice-requests files in input order (Q51 a).

    Q16: no gap is opened on a disputed record (a restatement, near-duplicate or rejected inference),
    and disputed records don't fill a missing section. Their links still count, so a disputed cue
    that led to an action still explains it.
    """
    config = config or GapsConfig()
    disputed = {r.record_id for r in records if r.status == Status.disputed}
    findings = [
        *rule_missing_cue(records),
        *rule_untested_hypothesis(records),
        *rule_no_alternatives(records),
        *rule_timeline_gap(records, config.timeline_gap_skip_types),
        *rule_unstated_confidence(records),
        *rule_missing_section([r for r in records if r.record_id not in disputed]),
        *rule_needs_confirmation(records),
        *rule_missing_frame(records),
        *rule_novice_request(records, requests or []),
    ]
    return [f for f in findings if not disputed.intersection(f.record_ids)]


# ---------------------------------------------------------------------------
# Supervisor
# ---------------------------------------------------------------------------


class Supervisor:
    def __init__(self, store: CaptureStore, config: CaptureConfig, embedder: Embedder | None = None):
        self.store = store
        self.config = config
        self.embedder = embedder

    # -- gaps ----------------------------------------------------------------

    def update_gaps(self, case_id: str, input_id: str | None = None) -> GapUpdate:
        """Run the rules; open new gaps; close open/asked gaps whose rule no longer fires.
        Answered gaps are left alone even if their rule fires again (never re-asked)."""
        input_id = input_id or self.store.latest_input_id(case_id)
        findings = find_gaps(self.store.get_case_records(case_id), self.config.gaps, self.requests(case_id))
        firing = set()
        update = GapUpdate()
        for f in findings:
            firing.add(f.fingerprint)
            existing = self.store.find_gap(case_id, f.fingerprint)
            if existing is None:
                update.opened.append(self.store.add_gap(case_id, f.rule, list(f.record_ids), f.target_record_id,
                                                        f.description, f.fingerprint))
            else:
                update.still_firing.append(existing.gap_id)
        for gap in self.store.list_gaps(case_id, {GapState.open, GapState.asked}):
            if gap.fingerprint not in firing:
                self.store.set_gap_state(gap.gap_id, GapState.answered, f"resolved by input {input_id}", input_id)
                update.resolved.append(gap.gap_id)
        return update

    def requests(self, case_id: str) -> list[NoviceRequestsFile]:
        """The case's novice-requests files, in input order. They were validated when stored."""
        return [NoviceRequestsFile.model_validate_json(i.text) for i in self.store.get_inputs(case_id)
                if i.kind == InputKind.novice_requests]

    def mark_asked(self, gap_id: str, question_id: str) -> None:
        gap = self._gap(gap_id)
        if gap.state != GapState.open:
            raise ValueError(f"gap {gap_id} is {gap.state.value}; only open gaps can be asked")
        self.store.set_gap_state(gap_id, GapState.asked, f"question {question_id}")

    def mark_answered(self, gap_id: str, input_id: str) -> None:
        gap = self._gap(gap_id)
        if gap.state == GapState.answered:
            return
        self.store.set_gap_state(gap_id, GapState.answered, f"answered by input {input_id}", input_id)

    def open_gaps(self, case_id: str) -> list[Gap]:
        return self.store.list_gaps(case_id, {GapState.open})

    def _gap(self, gap_id: str) -> Gap:
        gap = self.store.get_gap(gap_id)
        if gap is None:
            raise KeyError(f"unknown gap {gap_id!r}")
        return gap

    # -- specialist contexts -------------------------------------------------

    def _summary(self, case_id: str) -> str:
        summary = self.store.get_summary(case_id)
        return summary.text if summary else "No summary yet."

    def turning_point_context(self, case_id: str) -> SpecialistContext:
        """Hypotheses, decisions, cues, actions, observations and evidence, in timeline order."""
        records = [r for r in self.store.get_case_records(case_id) if r.item_type in TURNING_POINT_TYPES]
        confirmed = self.store.confirmed_record_ids(case_id)
        text = "\n".join(render_record(i, r, confirmed=r.record_id in confirmed)
                         for i, r in enumerate(records, start=1)) or "(no records)"
        return SpecialistContext(self._summary(case_id), records, text)

    def question_writer_context(self, case_id: str, gaps: list[Gap] | None = None) -> SpecialistContext:
        """Each open gap with the records within ±window timeline positions of its records.
        Records are numbered by their position in the whole case timeline."""
        timeline = self.store.get_case_records(case_id)
        confirmed = self.store.confirmed_record_ids(case_id)
        position = {r.record_id: i for i, r in enumerate(timeline)}
        window = self.config.questions.context_window
        gaps = self.open_gaps(case_id) if gaps is None else gaps
        shown: dict[str, Record] = {}
        blocks = []
        for gap in gaps:
            lines = [f"Gap {gap.gap_id} [{gap.rule.value}] {gap.description}"]
            indices = sorted({j for rid in gap.record_ids if rid in position
                              for j in range(max(0, position[rid] - window),
                                             min(len(timeline), position[rid] + window + 1))})
            for j in indices:
                r = timeline[j]
                shown[r.record_id] = r
                first, *rest = render_record(j + 1, r, confirmed=r.record_id in confirmed).split("\n")
                mark = "   <- gap record" if r.record_id in gap.record_ids else ""
                lines.extend(["  " + first + mark] + ["  " + line for line in rest])
            if not indices:
                lines.append("  (this gap is about the case as a whole)")
            blocks.append("\n".join(lines))
        records = [r for r in timeline if r.record_id in shown]
        return SpecialistContext(self._summary(case_id), records, "\n\n".join(blocks) or "(no open gaps)")

    def similar_cases(self, case_id: str, k: int | None = None) -> list[tuple[str, float]]:
        """Top-k other cases by similarity of their latest summaries (code, embeddings)."""
        if self.embedder is None:
            raise RuntimeError("similar_cases needs an embedder")
        k = k or self.config.linker.top_k
        cases = [c for c in self.store.list_cases() if self.store.get_summary(c) is not None]
        if case_id not in cases:
            return []
        others = [c for c in cases if c != case_id]
        if not others:
            return []
        texts = [self.store.get_summary(c).text for c in [case_id] + others]
        vectors = self.embedder.embed(texts, context={"case_id": case_id, "purpose": "case similarity"})
        scores = cosine(vectors[0], np.vstack(vectors[1:]))
        ranked = sorted(zip(others, scores.tolist()), key=lambda cs: -cs[1])
        return ranked[:k]

    def case_linker_context(self, case_id: str, other_case_ids: list[str] | None = None) -> SpecialistContext:
        """This case's turning points, then the turning points of the most similar other cases."""
        if other_case_ids is None:
            other_case_ids = [c for c, _ in self.similar_cases(case_id)]
        sections, records = [], []
        for cid in [case_id] + list(other_case_ids):
            tps = [r for r in self.store.get_case_records(cid) if r.item_type == ItemType.turning_point]
            confirmed = self.store.confirmed_record_ids(cid)
            records += tps
            title = "This case" if cid == case_id else "Other case"
            body = "\n".join(render_record(i, r, confirmed=r.record_id in confirmed)
                             for i, r in enumerate(tps, start=1)) or "(no turning points)"
            sections.append(f"{title}: {cid}\n{body}")
        return SpecialistContext(self._summary(case_id), records, "\n\n".join(sections))


def render_gaps(gaps: list[Gap]) -> str:
    if not gaps:
        return "(no gaps)"
    return "\n".join(f"{g.gap_id:5} {g.state.value:8} {g.rule.value:20} {g.description}" for g in gaps)
