"""Case sequencer (code, between sessions; T7): the learner's next lesson, from the links between
cases and the learner's history. Decisions Q35 (a), Q36 (a), Q37 (a) and Q38 (a) of 2026-12-16.

- **Pool (Q35 a):** a course file lists the lessons, one per case. Unreviewed lessons are refused
  unless allowed (as `tutor run`), and every lesson must pass its structural checks.
- **Concept:** the pool's cases joined by similar_to / differs_from links between their turning
  points (`get_linked_cases`, both directions). Concepts are taken in pool order.
- **Anchor (Q35 a):** a turning point that is a stage of its case's lesson and meets all of: a known
  trigger; the turning point and the trigger record active; the trigger record `documented` or
  `verified_evidence`, or supported (`supports`) by such a record; confidence not `low`. Among those,
  prefer one with a later stage in its lesson (so the return step can happen), then the most links
  to other cases in the pool, then pool order, then stage order.
- **Plan:**
  1. `anchor`: the anchor's lesson, from its first stage through the anchor's stage (Q36 a);
  2. `differs_from`: a case with a turning point that differs_from the anchor (pool order), opened
     with the cross-case question (Q37 a);
  3. `similar_to`: a case with a turning point similar_to the anchor, the one whose context tags
     overlap least with the anchor case's (Jaccard), then pool order;
  4. `return`: the anchor's lesson again, from the stage after the anchor's to the end.

  A step with no matching case is skipped, with a note. A step is done when the learner has finished
  a session that scored its turning point (anchor, return) or any turning point of its case.
- **Missed turning point (Q38 a):** before the plan, the learner's last finished session is read. If
  it has a `missed` turning point and was not itself a remedial pick, the next pick is a case not
  yet done with a turning point similar_to the missed one: a case outside every concept's plan
  first, then the most shared context tags, then pool order. At most
  `remedial_per_missed_turning_point` remedial picks per missed turning point.

History counts only finished coach or assessment sessions (modeling sessions score nothing). A pick
whose session did not finish is simply picked again, since nothing it did counts yet.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path

import yaml

from capture.retrieval import (
    NA,
    UNKNOWN,
    CaptureReader,
    CaseLink,
    Confidence,
    RecordView,
    Source,
    Status,
)
from core.config import resolve_path
from tutor.config import TutorConfig
from tutor.fading import support_for
from tutor.lesson import Lesson, check_lesson, load_lesson
from tutor.runtime import TutorApp
from tutor.schema import Mode, Support, TPOutcome
from tutor.session import TurnResult, TutorSession
from tutor.store import TutorStore

STRONG_SOURCES = (Source.documented, Source.verified_evidence)


class CourseError(ValueError):
    pass


class Step(StrEnum):
    anchor = "anchor"
    differs_from = "differs_from"
    similar_to = "similar_to"
    return_ = "return"
    remedial = "remedial"


@dataclass(frozen=True)
class Course:
    course_id: str
    title: str
    lessons: list[Lesson]  # pool order, one per case

    @property
    def case_ids(self) -> list[str]:
        return [lesson.case_id for lesson in self.lessons]

    def lesson_for(self, case_id: str) -> Lesson:
        return next(lesson for lesson in self.lessons if lesson.case_id == case_id)


def load_course(path: str | Path, lessons_dir: str | Path, reader: CaptureReader,
                allow_unreviewed: bool = False) -> Course:
    """Read a course file and its lessons; refuse anything the sequencer can't run."""
    p = resolve_path(path)
    data = yaml.safe_load(p.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or set(data) - {"course_id", "title", "lessons"} \
            or not data.get("course_id") or not data.get("lessons"):
        raise CourseError(f"{p}: expected course_id, title and a list of lessons")
    known = {c.case_id for c in reader.list_cases()}
    lessons: list[Lesson] = []
    for lesson_id in data["lessons"]:
        file = resolve_path(lessons_dir) / f"{lesson_id}.json"
        if not file.exists():
            raise CourseError(f"{p}: no lesson file {file}")
        lesson = load_lesson(file)
        if not lesson.reviewed and not allow_unreviewed:
            raise CourseError(f"lesson {lesson.lesson_id} has not been reviewed: approve it (tutor lesson approve), "
                              "or pass --allow-unreviewed for testing")
        if lesson.case_id not in known:
            raise CourseError(f"lesson {lesson.lesson_id}: case {lesson.case_id} is not in the capture database")
        if any(other.case_id == lesson.case_id for other in lessons):
            raise CourseError(f"{p}: two lessons for case {lesson.case_id}; a course has one lesson per case")
        if problems := check_lesson(lesson, reader):
            raise CourseError(f"lesson {lesson.lesson_id} fails {len(problems)} structural check(s): {problems[0]}")
        lessons.append(lesson)
    return Course(data["course_id"], data.get("title", data["course_id"]), lessons)


@dataclass(frozen=True)
class Anchor:
    case_id: str
    record_id: str
    stage_index: int
    links: int
    why: str


@dataclass(frozen=True)
class PlanStep:
    step: Step
    case_id: str
    lesson_id: str
    start_stage: int
    end_stage: int | None  # None: to the lesson's end
    record_id: str  # the turning point the step is about
    reason: str


@dataclass
class Concept:
    index: int  # 1-based
    case_ids: list[str]
    anchor: Anchor | None = None
    plan: list[PlanStep] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class Pick:
    step: Step
    lesson: Lesson
    start_stage: int
    end_stage: int | None
    cross_case: bool
    for_record_id: str  # remedial: the missed turning point; "none" otherwise
    reason: str
    support: Support

    def stages_text(self) -> str:
        n = len(self.lesson.stages)
        end = n - 1 if self.end_stage is None else self.end_stage
        if self.start_stage == 0 and end == n - 1:
            return "whole lesson"
        return f"stage {self.start_stage + 1}" if self.start_stage == end else f"stages {self.start_stage + 1}–{end + 1}"


@dataclass
class Outcome:
    stage_id: str
    record_id: str
    outcome: str


@dataclass
class History:
    seen_records: set[str] = field(default_factory=set)  # turning points scored in finished sessions
    seen_cases: set[str] = field(default_factory=set)
    last_session: str | None = None  # the last finished session with an outcome
    last_lesson: str = ""
    last_outcomes: list[Outcome] = field(default_factory=list)
    last_step: str | None = None  # its pick's step, if the sequencer picked it
    remedial_for: dict[str, int] = field(default_factory=dict)  # missed turning point -> remedial picks


@dataclass
class NextResult:
    pick: Pick | None
    notes: list[str]


class Sequencer:
    def __init__(self, course: Course, reader: CaptureReader, store: TutorStore, cfg: TutorConfig):
        self.course = course
        self.reader = reader
        self.store = store
        self.cfg = cfg
        self._pool = {cid: n for n, cid in enumerate(course.case_ids)}
        self._links = {cid: [link for link in reader.get_linked_cases(cid) if link.other_case_id in self._pool]
                       for cid in course.case_ids}
        self._tags = {cid: _case_tags(reader, cid) for cid in course.case_ids}
        self.concepts = self._concepts()

    # -- concepts, anchors and plans (from the capture database only) -----------------------

    def _concepts(self) -> list[Concept]:
        parent = {cid: cid for cid in self._pool}

        def root(c: str) -> str:
            while parent[c] != c:
                c = parent[c]
            return c
        for cid, links in self._links.items():
            for link in links:
                a, b = root(cid), root(link.other_case_id)
                if a != b:
                    parent[max(a, b, key=self._pool.get)] = min(a, b, key=self._pool.get)
        groups: dict[str, list[str]] = {}
        for cid in self.course.case_ids:
            groups.setdefault(root(cid), []).append(cid)
        concepts = [Concept(n, cases) for n, cases in enumerate(groups.values(), start=1)]
        for concept in concepts:
            self._plan(concept)
        return concepts

    def _stage_of(self, case_id: str, record_id: str) -> int | None:
        stages = self.course.lesson_for(case_id).stages
        return next((k for k, st in enumerate(stages) if st.turning_point_record_id == record_id), None)

    def _tp_links(self, record_id: str, relation: str | None = None) -> list[CaseLink]:
        case_id = self.reader.get_records([record_id])[0].case_id
        return [link for link in self._links[case_id]
                if link.record_id == record_id and (relation is None or link.relation.value == relation)]

    def anchor_problems(self, tp: RecordView) -> list[str]:
        """Why a turning point can't be an anchor (empty: it can)."""
        problems = []
        if self._stage_of(tp.case_id, tp.record_id) is None:
            problems.append("not a stage of its case's lesson")
        if tp.trigger in (UNKNOWN, NA, ""):
            problems.append("trigger unknown")
        if tp.status != Status.active:
            problems.append(f"turning point {tp.status.value}")
        if tp.confidence == Confidence.low:
            problems.append("low confidence")
        if tp.trigger not in (UNKNOWN, NA, ""):
            trigger = next(iter(self.reader.get_records([tp.trigger])), None)
            if trigger is None:
                problems.append(f"trigger record {tp.trigger} missing")
            else:
                if trigger.status != Status.active:
                    problems.append(f"trigger record {trigger.record_id} {trigger.status.value}")
                supporters = [r.source_record_id for r in trigger.referenced_by if r.type.value == "supports"]
                strong = trigger.source in STRONG_SOURCES or any(
                    r.source in STRONG_SOURCES and r.status == Status.active
                    for r in self.reader.get_records(supporters))
                if not strong:
                    problems.append(f"trigger record {trigger.record_id} is not documented or verified evidence, "
                                    "and no such record supports it")
        return problems

    def _anchor(self, concept: Concept) -> Anchor | None:
        ranked = []
        for cid in concept.case_ids:
            n_stages = len(self.course.lesson_for(cid).stages)
            for tp in self.reader.get_turning_points(cid):
                problems = self.anchor_problems(tp)
                if problems:
                    concept.notes.append(f"{tp.record_id} ({cid}) can't be the anchor: {'; '.join(problems)}.")
                    continue
                stage = self._stage_of(cid, tp.record_id)
                links = len(self._tp_links(tp.record_id))
                later = stage < n_stages - 1
                ranked.append(((not later, -links, self._pool[cid], stage), cid, tp.record_id, stage, links, later))
        if not ranked:
            return None
        ranked.sort()
        _, cid, rid, stage, links, later = ranked[0]
        why = (f"known trigger, documented or verified evidence, {links} link(s) to other cases"
               + (", and a later turning point in its case" if later else ", no later turning point in its case"))
        return Anchor(cid, rid, stage, links, why)

    def _plan(self, concept: Concept) -> None:
        anchor = self._anchor(concept)
        concept.anchor = anchor
        if anchor is None:
            concept.notes.append("No turning point qualifies as the anchor, so this concept is skipped.")
            return
        a_lesson = self.course.lesson_for(anchor.case_id)
        last = len(a_lesson.stages) - 1
        n = concept.index
        concept.plan.append(PlanStep(
            Step.anchor, anchor.case_id, a_lesson.lesson_id, 0, None if anchor.stage_index == last else anchor.stage_index,
            anchor.record_id,
            f"Concept {n}: the anchor case. Its turning point {anchor.record_id} is the anchor ({anchor.why}); "
            f"this session runs up to it."))
        used = {anchor.case_id}
        differs = sorted((link for link in self._tp_links(anchor.record_id, "differs_from")
                          if link.other_case_id not in used), key=lambda link: self._pool[link.other_case_id])
        if differs:
            link = differs[0]
            used.add(link.other_case_id)
            concept.plan.append(PlanStep(
                Step.differs_from, link.other_case_id, self.course.lesson_for(link.other_case_id).lesson_id, 0, None,
                link.other_record_id,
                f"Concept {n}: its turning point {link.other_record_id} differs_from the anchor {anchor.record_id}. "
                "It opens with the cross-case question."))
        else:
            concept.notes.append(f"No case in the pool has a turning point that differs_from {anchor.record_id}.")
        similar = [link for link in self._tp_links(anchor.record_id, "similar_to") if link.other_case_id not in used]
        if similar:
            similar.sort(key=lambda link: (_jaccard(self._tags[link.other_case_id], self._tags[anchor.case_id]),
                                           self._pool[link.other_case_id]))
            link = similar[0]
            overlap = _jaccard(self._tags[link.other_case_id], self._tags[anchor.case_id])
            used.add(link.other_case_id)
            concept.plan.append(PlanStep(
                Step.similar_to, link.other_case_id, self.course.lesson_for(link.other_case_id).lesson_id, 0, None,
                link.other_record_id,
                f"Concept {n}: its turning point {link.other_record_id} is similar_to the anchor {anchor.record_id}, "
                f"with the least context-tag overlap with the anchor case ({overlap:.2f})."))
        else:
            concept.notes.append(f"No case in the pool has a turning point similar_to {anchor.record_id}.")
        if anchor.stage_index < last:
            nxt = a_lesson.stages[anchor.stage_index + 1]
            concept.plan.append(PlanStep(
                Step.return_, anchor.case_id, a_lesson.lesson_id, anchor.stage_index + 1, None,
                nxt.turning_point_record_id,
                f"Concept {n}: back to the anchor case, from its next turning point {nxt.turning_point_record_id}."))
        else:
            concept.notes.append(f"The anchor {anchor.record_id} is its lesson's last stage, so there is no return step.")

    # -- the learner's history (tutor.db) ------------------------------------------------------

    def history(self, learner_id: str) -> History:
        h = History()
        for row in self.store.learner_sessions(learner_id):
            if row["mode"] not in (Mode.coach.value, Mode.assessment.value):
                continue
            if not self.store.load_state(row["session_id"]).ended:
                continue
            outcomes = [Outcome(o["stage_id"], o["turning_point_id"], o["outcome"])
                        for o in self.store.tp_outcomes(row["session_id"])]
            if not outcomes:
                continue
            h.seen_records |= {o.record_id for o in outcomes}
            h.seen_cases.add(row["case_id"])
            pick = self.store.pick_for_session(row["session_id"])
            h.last_session, h.last_lesson, h.last_outcomes = row["session_id"], row["lesson_id"], outcomes
            h.last_step = pick["step"] if pick else None
        for pick in self.store.picks(learner_id):
            if pick["step"] == Step.remedial.value:
                h.remedial_for[pick["for_record_id"]] = h.remedial_for.get(pick["for_record_id"], 0) + 1
        return h

    def _done(self, step: PlanStep, h: History) -> bool:
        if step.step in (Step.anchor, Step.return_):
            return step.record_id in h.seen_records
        return step.case_id in h.seen_cases

    # -- the pick ----------------------------------------------------------------------------

    def next(self, learner_id: str, mode: Mode = Mode.coach) -> NextResult:
        h = self.history(learner_id)
        notes: list[str] = []
        support = (support_for(self.store, learner_id, self.cfg) if mode == Mode.coach
                   else Support(start_hint_level=0, probes_before_hint=self.cfg.probes_before_hint))
        remedial = self._remedial(h, notes, support)
        if remedial is not None:
            return NextResult(remedial, notes)
        for concept in self.concepts:
            for step in concept.plan:
                if not self._done(step, h):
                    lesson = self.course.lesson_for(step.case_id)
                    return NextResult(Pick(step.step, lesson, step.start_stage, step.end_stage,
                                           step.step == Step.differs_from, "none", step.reason, support), notes)
        unused = [cid for cid in self.course.case_ids if cid not in h.seen_cases]
        notes.append("Every concept in the course is done."
                     + (f" Not used: {', '.join(self.course.lesson_for(c).lesson_id for c in unused)} "
                        "(tutor run can still run them)." if unused else ""))
        return NextResult(None, notes)

    def _remedial(self, h: History, notes: list[str], support: Support) -> Pick | None:
        if h.last_session is None:
            return None
        if h.last_step == Step.remedial.value:
            missed = [o for o in h.last_outcomes if o.outcome == TPOutcome.missed.value]
            if missed:
                notes.append(f"{', '.join(o.record_id for o in missed)} missed in a remedial session "
                             f"({h.last_session}); remedial cases don't chain.")
            return None
        in_plan = {step.case_id for concept in self.concepts for step in concept.plan}
        for o in h.last_outcomes:
            if o.outcome != TPOutcome.missed.value or o.record_id not in self._record_cases():
                continue
            if h.remedial_for.get(o.record_id, 0) >= self.cfg.sequencer.remedial_per_missed_turning_point:
                notes.append(f"{o.record_id} was missed, but it already had its remedial case.")
                continue
            own_case = self._record_cases()[o.record_id]
            cands = [link for link in self._tp_links(o.record_id, "similar_to")
                     if link.other_case_id != own_case and link.other_case_id not in h.seen_cases]
            if not cands:
                notes.append(f"{o.record_id} was missed, and no case not yet done has a turning point similar_to it.")
                continue
            cands.sort(key=lambda link: (link.other_case_id in in_plan,
                                         -len(self._tags[link.other_case_id] & self._tags[own_case]),
                                         self._pool[link.other_case_id]))
            link = cands[0]
            reason = (f"The turning point {o.record_id} was missed in {h.last_lesson} (session {h.last_session}). "
                      f"This case has a similar turning point ({link.other_record_id} similar_to {o.record_id}) "
                      "and comes before new material.")
            return Pick(Step.remedial, self.course.lesson_for(link.other_case_id), 0, None, False, o.record_id,
                        reason, support)
        return None

    def _record_cases(self) -> dict[str, str]:
        """Turning point -> case, for the pool's lessons."""
        if not hasattr(self, "_tp_cases"):
            self._tp_cases = {st.turning_point_record_id: lesson.case_id
                              for lesson in self.course.lessons for st in lesson.stages}
        return self._tp_cases

    # -- explaining ----------------------------------------------------------------------------

    def explain(self) -> str:
        lines = [f"Course {self.course.course_id} ({self.course.title}): {len(self.course.lessons)} lesson(s)."]
        for c in self.concepts:
            lines.append(f"Concept {c.index}: cases {', '.join(c.case_ids)}.")
            if c.anchor:
                lines.append(f"  Anchor: {c.anchor.record_id} in {c.anchor.case_id} ({c.anchor.why}).")
            for k, step in enumerate(c.plan, start=1):
                end = "end" if step.end_stage is None else f"stage {step.end_stage + 1}"
                lines.append(f"  {k}. {step.step.value}: {step.lesson_id}, stage {step.start_stage + 1} to {end} "
                             f"(turning point {step.record_id})")
            lines += [f"  Note: {note}" for note in c.notes]
        return "\n".join(lines)


def start_pick(app: TutorApp, course: Course, pick: Pick, learner_id: str,
               mode: Mode = Mode.coach) -> tuple[TutorSession, TurnResult]:
    """Start the picked session and record the pick (sequencer_picks)."""
    session, result = app.start(pick.lesson, learner_id, mode, support=pick.support, start_stage=pick.start_stage,
                                end_stage=pick.end_stage, cross_case=pick.cross_case)
    with app.store.transaction():
        app.store.add_pick(learner_id=learner_id, session_id=session.session_id, course_id=course.course_id,
                           lesson_id=pick.lesson.lesson_id, case_id=pick.lesson.case_id, step=pick.step.value,
                           start_stage=pick.start_stage, end_stage=pick.end_stage, cross_case=pick.cross_case,
                           for_record_id=pick.for_record_id, reason=pick.reason,
                           support_json=json.dumps(session.state.support.model_dump(mode="json")))
    return session, result


def format_pick(learner_id: str, pick: Pick, mode: Mode) -> str:
    s = pick.support
    support = (f"tier {s.tier.value}; start at hint level {s.start_hint_level}; probes before a hint "
               f"{s.probes_before_hint}" + ("; level-1 hints release data" if s.data_hints else "")
               + ("; open probes" if s.open_probes else "")
               + ("; asked to explain their reasoning" if s.explain_reasoning else ""))
    return "\n".join([
        f"Next for learner {learner_id}: {pick.lesson.lesson_id} (case {pick.lesson.case_id}), {pick.stages_text()}, "
        f"{mode.value} mode. Step: {pick.step.value}" + (" (opens with the cross-case question)." if pick.cross_case
                                                          else "."),
        f"Why: {pick.reason}",
        f"Support: {support}." + (f" Basis: {s.basis}." if s.basis and mode == Mode.coach else ""),
    ])


def _case_tags(reader: CaptureReader, case_id: str) -> set[str]:
    return {tag.strip().lower() for r in reader.get_timeline(case_id) for tag in r.context_tags if tag.strip()}


def _jaccard(a: set[str], b: set[str]) -> float:
    return len(a & b) / len(a | b) if a | b else 0.0
