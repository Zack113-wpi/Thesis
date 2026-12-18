"""Lesson compiler, step 1 (code): assign every case record to its place in the lesson.

The default rules approved 2026-12-16 (`reports/t6_proposal_2026-12-16.md`). Stages are the case's
turning points in timeline order. Two kinds of turning point make no stage (fixed at T8): a restatement,
which is excluded like any other (Q20), and one revised by another turning point that makes a stage
(the expert told it again; the later telling stands in for it). Stage k's stretch is the records after turning point k-1 up to
turning point k; records after the last turning point belong to the last stage. "Early" means before
the case's first hypothesis, action, evidence or cue record.

| Record | Goes to |
| --- | --- |
| `outcome`, `open_question`, `reflection` | closing |
| a restatement or near-duplicate (disputed by the pair checker or by merge) | excluded, with its status reason (Q20) |
| early `situation`, `system_context`, `constraint` or `observation` | the brief |
| later `situation` or `system_context` | released at the start of its stage |
| later `observation`, before its stage's decision | a requestable check, available from stage 1 unless linked to a later stage's trigger cue or to a hypothesis, alternative or decision of a later stage (then that stage). An action that `led_to` observations makes one check of them: the action gives the name, the observations the result (Q29). |
| `observation` after its stage's decision | held back in its stage |
| anything else (`hypothesis`, `alternative`, `evidence`, `decision`, `action`, `cue`, `turning_point`, `resolution_criterion`, `problem_formulation`, `assumption`, a later `constraint`) | held back in its stage |

A stage's decision is a decision of the stage at or after its turning point's trigger cue (Q58 a, P4);
when the trigger is unknown, any decision of the stage. A decision before the trigger cue belongs to the
investigation in the old frame (P4's follow-up round added "did not order a bearing change" there), so
it doesn't end what the novice can ask for.

A stage's trigger check is the check one of whose records is the turning point's trigger cue or is
linked to it. When the turning point's trigger is unknown, the compiler's LLM proposes it (Q30).
"Linked" means a relation either way.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from capture.retrieval import (
    NA,
    UNKNOWN,
    ItemType,
    RecordView,
    RelationType,
    Status,
    TargetKind,
)

CLOSING = (ItemType.outcome, ItemType.open_question, ItemType.reflection)
EARLY_RELEASED = (ItemType.situation, ItemType.system_context, ItemType.constraint, ItemType.observation)
LATER_RELEASED = (ItemType.situation, ItemType.system_context)
REASONING = (ItemType.hypothesis, ItemType.action, ItemType.evidence, ItemType.cue)
LATER_STAGE_LINKS = (ItemType.hypothesis, ItemType.alternative, ItemType.decision)
RESTATEMENT_PREFIXES = ("restates ", "near-duplicate of ")


class NoTurningPoints(ValueError):
    pass


@dataclass
class Placement:
    kind: str  # brief | start | check | held | closing | excluded
    stage: int | None  # 0-based, for start, check and held
    reason: str


@dataclass
class CheckPlan:
    stage: int
    record_ids: list[str]  # observations in timeline order; the first is the check's source_record_id
    action_id: str | None  # the action that led to them (the name comes from it)
    is_trigger: bool = False


@dataclass
class Assignment:
    case_id: str
    records: dict[str, RecordView]  # timeline order
    turning_points: list[RecordView]
    placements: dict[str, Placement]
    checks: list[CheckPlan]
    position_stage: dict[str, int]  # the stage each record's timeline position falls in
    notes: list[str] = field(default_factory=list)  # for the compile report

    def ids(self, kind: str, stage: int | None = None) -> list[str]:
        return [rid for rid, p in self.placements.items() if p.kind == kind and (stage is None or p.stage == stage)]

    def stage_checks(self, stage: int) -> list[CheckPlan]:
        return [c for c in self.checks if c.stage == stage]

    def trigger_known(self, stage: int) -> bool:
        return self.turning_points[stage].trigger not in (UNKNOWN, NA, "")

    def hold_back(self, record_id: str, reason: str) -> None:
        """Move a released or check record to held back (a record with no neutral content): a check's
        record stays in its check's stage, and the check shrinks or goes; a brief item goes to the
        stage its position falls in."""
        stage = self.placements[record_id].stage
        if stage is None:
            stage = self.position_stage[record_id]
        self.placements[record_id] = Placement("held", stage, reason)
        for c in self.checks:
            if record_id in c.record_ids:
                c.record_ids.remove(record_id)
        self.checks = [c for c in self.checks if c.record_ids]


def linked(a: RecordView, b_id: str) -> bool:
    """A relation between the two records, either way."""
    return any(rel.target_kind == TargetKind.record and rel.target_id == b_id for rel in a.relations) or any(
        rel.source_record_id == b_id for rel in a.referenced_by)


def is_restatement(r: RecordView) -> bool:
    return r.status == Status.disputed and r.status_reason.startswith(RESTATEMENT_PREFIXES)


def stage_turning_points(timeline: list[RecordView]) -> list[RecordView]:
    """The turning points that make stages, in timeline order: not restatements, and not revised by
    another turning point that makes a stage."""
    kept = [r for r in timeline if r.item_type == ItemType.turning_point and not is_restatement(r)]
    revised = {rel.target_id for r in kept for rel in r.relations if rel.type == RelationType.revises}
    return [r for r in kept if r.record_id not in revised]


def assign(case_id: str, timeline: list[RecordView]) -> Assignment:
    records = {r.record_id: r for r in timeline}
    tps = stage_turning_points(timeline)
    if not tps:
        raise NoTurningPoints(f"case {case_id!r} has no turning points that can make a stage; a lesson needs at "
                              "least one")
    reasoning = [r.sequence for r in timeline if r.item_type in REASONING]
    first = min(reasoning) if reasoning else float("inf")

    def stage_of(r: RecordView) -> int:
        return next((k for k, tp in enumerate(tps) if r.sequence <= tp.sequence), len(tps) - 1)

    def ends_checks(d: RecordView) -> bool:
        """Q58 (a): only a decision at or after its stage's trigger cue (any decision when it is unknown)."""
        cue = records.get(tps[stage_of(d)].trigger)
        return cue is None or d.sequence >= cue.sequence

    decisions = [r for r in timeline if r.item_type == ItemType.decision and not is_restatement(r) and ends_checks(r)]

    def after_decision(r: RecordView) -> bool:
        return any(d.sequence < r.sequence and stage_of(d) == stage_of(r) for d in decisions)

    def check_stage(r: RecordView) -> tuple[int, str]:
        for j, tp in enumerate(tps[1:], start=1):
            if tp.trigger in records and (r.record_id == tp.trigger or linked(r, tp.trigger)):
                return j, f"linked to stage {j + 1}'s trigger cue {tp.trigger}"
        later = sorted({stage_of(o) for o in timeline
                        if o.item_type in LATER_STAGE_LINKS and stage_of(o) > 0 and linked(r, o.record_id)})
        if later:
            return later[0], f"linked to a hypothesis, alternative or decision of stage {later[0] + 1}"
        return 0, "available from stage 1"

    placements: dict[str, Placement] = {}
    check_records: list[RecordView] = []
    for r in timeline:
        t, k = r.item_type, stage_of(r)
        if t in CLOSING:
            placements[r.record_id] = Placement("closing", None, f"{t.value}")
        elif is_restatement(r):
            placements[r.record_id] = Placement("excluded", None, r.status_reason)
        elif t in EARLY_RELEASED and r.sequence < first:
            placements[r.record_id] = Placement("brief", None, f"early {t.value}")
        elif t in LATER_RELEASED:
            placements[r.record_id] = Placement("start", k, f"later {t.value}")
        elif t == ItemType.observation and after_decision(r):
            placements[r.record_id] = Placement("held", k, "observation after its stage's decision")
        elif t == ItemType.observation:
            s, why = check_stage(r)
            placements[r.record_id] = Placement("check", s, f"later observation, {why}")
            check_records.append(r)
        else:
            placements[r.record_id] = Placement("held", k, t.value)

    checks = _group_checks(check_records, records, placements)
    a = Assignment(case_id, records, tps, placements, checks, {r.record_id: stage_of(r) for r in timeline})
    for k, tp in enumerate(tps):
        if not a.trigger_known(k):
            a.notes.append(f"stage {k + 1}: turning point {tp.record_id} has no known trigger; the LLM proposes it (Q30)")
            continue
        found = [c for c in a.stage_checks(k)
                 if any(rid == tp.trigger or linked(records[rid], tp.trigger) for rid in c.record_ids)]
        if found:
            found[0].is_trigger = True
        else:
            a.notes.append(f"stage {k + 1}: no check of the stage is the trigger cue {tp.trigger} or linked to it")
    return a


def _group_checks(observations: list[RecordView], records: dict[str, RecordView],
                  placements: dict[str, Placement]) -> list[CheckPlan]:
    """One check per action that led to observations (the earliest such action that isn't excluded),
    one per other observation. A group's stage is its members' latest."""
    groups: dict[str, CheckPlan] = {}
    out: list[CheckPlan] = []
    for r in observations:
        actions = [records[rel.source_record_id] for rel in r.referenced_by
                   if rel.type == RelationType.led_to and rel.source_record_id in records
                   and records[rel.source_record_id].item_type == ItemType.action
                   and placements.get(rel.source_record_id, Placement("", None, "")).kind != "excluded"]
        stage = placements[r.record_id].stage
        if not actions:
            out.append(CheckPlan(stage, [r.record_id], None))
            continue
        action = min(actions, key=lambda x: x.sequence)
        plan = groups.get(action.record_id)
        if plan is None:
            plan = groups[action.record_id] = CheckPlan(stage, [], action.record_id)
            out.append(plan)
        plan.record_ids.append(r.record_id)
        plan.stage = max(plan.stage, stage)
    for plan in out:
        for rid in plan.record_ids:
            placements[rid].stage = plan.stage
    return out
