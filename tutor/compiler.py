"""Lesson compiler (T6): a captured case in, a lesson script with `reviewed: false` out.

`tutor compile --case <case_id>` runs it. Decided 2026-12-16 (`reports/t6_proposal_2026-12-16.md`).

1. **Read** the case through `capture/retrieval.py` (the tutor's only way into capture data).
2. **Assign** every record in code (`tutor/assignment.py`): brief, the start of a stage, a check,
   held back, closing, or excluded with a reason. One stage per turning point.
3. **Draft** with the LLM (strong tier). Code validates each draft; a draft that still fails after one
   retry stops the compile, and nothing is written.
   - `tutor.lesson_compiler_texts`: the neutral text of every released item, and each check's name,
     aliases and result (Q28 b: every raw value appears verbatim). A record with no neutral content
     (interpretation only) is moved to held back and listed for the reviewer.
   - `tutor.lesson_compiler_terms`: the key terms. A term that appears in released text (data the
     novice must see) is dropped and listed, not a failure.
   - `tutor.lesson_compiler_stage`, once per stage: the rubric (alternative frames drawn from
     `alternative` records), the survival question and hints 1-3, which never use a key term and
     whose level 3 names the trigger check. It also says whether the frame after names a new
     explanation (Q27 c). When the turning point's trigger is unknown it proposes the trigger record
     and the trigger check (Q30 b), checked against the stage's own records and checks.
4. **Assemble**: IDs b1.., s1, s1-1.., s1-<check name>; tags copied from the source records; version 1.
5. **Check**: the structural checks (`check_lesson`), and Q21 (b)'s similarity test: every text the
   novice sees before a stage's reveal is compared with the held-back records of that stage and later
   ones; a sentence at `leak_threshold` or above is listed (the leak checker's own test).
6. **Report** (`format_compile_report`): flags for the reviewer, problems, similarity hits, key terms,
   the assignment table and every draft. The lesson is written even when a structural check fails;
   `tutor lesson approve` refuses it until the reviewer has fixed the file.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from pydantic import BaseModel, ConfigDict

from capture.retrieval import NA, NONE, UNKNOWN, CaptureReader, ItemType, RecordView
from core.embeddings import Embedder
from core.llm import LLMClient, LLMResult
from tutor.assignment import Assignment, CheckPlan, NoTurningPoints, assign
from tutor.config import TutorConfig
from tutor.gate import LessonData
from tutor.leak import LeakChecker
from tutor.lesson import (
    UNKNOWN_TRIGGER_TYPES,
    Brief,
    Closing,
    Excluded,
    HintLadder,
    Lesson,
    Problem,
    ReleasedItem,
    RequestableCheck,
    Rubric,
    Stage,
    check_lesson,
    key_terms_in,
)
from tutor.review import stage_start_flags

TEXTS_AGENT = "tutor.lesson_compiler_texts"
TERMS_AGENT = "tutor.lesson_compiler_terms"
STAGE_AGENT = "tutor.lesson_compiler_stage"

NO_VALUE = (NONE, NA, UNKNOWN, "")
NO_NEUTRAL_CONTENT = "no neutral content (interpretation only), per the compiler's texts draft"
# A pair-checker note that says the record adds something; not "adds no detail", "adds nothing" or "does not
# add" (T8: the Q46 prompt words most "same" notes that way).
ADDS_DETAIL = re.compile(r"(?<!not )(?<!n't )\badds?\b(?!\s+(?:no|nothing)\b)", re.IGNORECASE)


# ---------------------------------------------------------------------------
# LLM output models
# ---------------------------------------------------------------------------


class _Out(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ItemDraft(_Out):
    key: str
    neutral: bool
    text: str


class CheckDraft(_Out):
    key: str
    name: str
    aliases: list[str]
    result_text: str
    interpretive_record_ids: list[str]


class TextsOutput(_Out):
    items: list[ItemDraft]
    checks: list[CheckDraft]


class TermsOutput(_Out):
    key_terms: list[str]


class StageDraft(_Out):
    frame_before: str
    frame_after: str
    frame_after_names_new_explanation: bool
    behavior_change: str
    acceptable_alternative_frames: list[str]
    survival_question: str
    hint_1: str
    hint_2: str
    hint_3: str
    trigger_record_id: str
    trigger_check_id: str
    trigger_reason: str


# ---------------------------------------------------------------------------
# Results
# ---------------------------------------------------------------------------


class CompileError(Exception):
    """The compile stopped; nothing was written."""

    def __init__(self, message: str, problems: list[str] | None = None):
        super().__init__(message)
        self.problems = problems or []


@dataclass(frozen=True)
class SimilarityHit:
    where: str
    sentence: str
    record_id: str
    score: float


@dataclass
class CompileResult:
    lesson: Lesson
    assignment: Assignment
    texts: TextsOutput
    proposed_terms: list[str]
    dropped_terms: list[tuple[str, str]]  # (term, where it appears in released text)
    stage_drafts: list[StageDraft]
    problems: list[Problem]  # structural checks
    similarity: list[SimilarityHit]  # Q21 (b)
    flags: list[str]  # for the reviewer
    call_ids: list[int] = field(default_factory=list)
    threshold: float = 0.0


def default_lesson_id(case_id: str) -> str:
    return re.sub(r"[^A-Za-z0-9]", "_", case_id)


def has_value(raw: str) -> bool:
    return raw.strip().lower() not in NO_VALUE


def _value_form(text: str) -> str:
    return re.sub(r"\s+", " ", text.replace("→", "->")).strip().lower()


def contains_value(text: str, raw: str) -> bool:
    """The raw value appears in the text as written (ignoring case and runs of spaces; "→" counts as "->")."""
    return _value_form(raw) in _value_form(text)


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:40].rstrip("-") or "check"


def _line(r: RecordView) -> str:
    raw = f" · raw value: {r.raw_value}" if has_value(r.raw_value) else ""
    return f"- {r.record_id} ({r.item_type.value}{raw}): {r.content}"


def _blank(text: str) -> bool:
    return text.strip().lower() in NO_VALUE


# ---------------------------------------------------------------------------
# The compiler
# ---------------------------------------------------------------------------


class LessonCompiler:
    def __init__(self, llm: LLMClient, reader: CaptureReader, config: TutorConfig, embedder: Embedder | None = None):
        self.llm = llm
        self.reader = reader
        self.config = config
        self.cc = config.compiler
        self.embedder = embedder
        self.call_ids: list[int] = []

    def compile(self, case_id: str, lesson_id: str | None = None) -> CompileResult:
        lesson_id = lesson_id or default_lesson_id(case_id)
        self.call_ids = []
        try:
            a = assign(case_id, self.reader.get_timeline(case_id))
        except NoTurningPoints as e:
            raise CompileError(str(e)) from e
        ctx = {"case_id": case_id, "lesson_id": lesson_id}
        flags: list[str] = []

        texts = self._texts(a, ctx)
        drafts_by_key = {d.key: d for d in texts.checks}
        plans = {f"C{i}": plan for i, plan in enumerate(a.checks, start=1)}
        item_texts = {d.key: d.text.strip() for d in texts.items if d.neutral}
        for d in texts.items:
            if not d.neutral:
                a.hold_back(d.key, NO_NEUTRAL_CONTENT)
                flags.append(f"{d.key} held back: no neutral content. \"{a.records[d.key].content}\"")
        for key, d in drafts_by_key.items():
            for rid in d.interpretive_record_ids:
                a.hold_back(rid, NO_NEUTRAL_CONTENT)
                flags.append(f"{rid} held back from check {key}: no neutral content. \"{a.records[rid].content}\"")

        brief, starts = self._released(a, item_texts)
        checks = self._checks(a, plans, drafts_by_key)
        released_texts = [(i.item_id, i.text) for i in brief.released]
        released_texts += [(i.item_id, i.text) for k in sorted(starts) for i in starts[k]]
        released_texts += [(c.check_id, t) for k in sorted(checks) for c, _ in checks[k] for t in (c.name, c.result_text)]
        proposed, terms, dropped = self._key_terms(a, released_texts, ctx)

        stages, drafts = [], []
        for k, tp in enumerate(a.turning_points):
            draft, trigger_check = self._stage(a, k, brief, starts, checks, terms, ctx)
            drafts.append(draft)
            stage_checks = [c.model_copy(update={"is_trigger": c.check_id == trigger_check}) for c, _ in checks.get(k, [])]
            stages.append(Stage(
                stage_id=f"s{k + 1}", turning_point_record_id=tp.record_id,
                released_at_start=starts.get(k, []), requestable_checks=stage_checks,
                held_back_record_ids=a.ids("held", k),
                rubric=Rubric(frame_before=draft.frame_before, trigger_record_id=draft.trigger_record_id,
                              frame_after=draft.frame_after, behavior_change=draft.behavior_change,
                              acceptable_alternative_frames=[f.strip() for f in draft.acceptable_alternative_frames],
                              survival_question=draft.survival_question),
                hint_ladder=HintLadder.model_validate({"1": draft.hint_1, "2": draft.hint_2, "3": draft.hint_3})))
            flags += self._stage_flags(a, k, draft, trigger_check, checks.get(k, []))

        closing_ids = a.ids("closing")
        lesson = Lesson(
            lesson_id=lesson_id, case_id=case_id, version=1, reviewed=False, key_terms=terms, brief=brief,
            stages=stages,
            closing=Closing(
                outcome_ids=[r for r in closing_ids if a.records[r].item_type == ItemType.outcome],
                open_question_ids=[r for r in closing_ids if a.records[r].item_type == ItemType.open_question],
                reflection_ids=[r for r in closing_ids if a.records[r].item_type == ItemType.reflection]),
            excluded=[Excluded(record_id=r, reason=a.placements[r].reason) for r in a.ids("excluded")])

        flags += [f"Key term \"{t}\" dropped: it appears in released text ({where})." for t, where in dropped]
        flags += [f"{r} excluded, but the pair checker's note says it adds something: {a.placements[r].reason} "
                  f"(Q20: move the detail into the released text of the record it restates, if it matters)"
                  for r in a.ids("excluded") if ADDS_DETAIL.search(a.placements[r].reason)]
        flags += [f"Assignment: {n}" for n in a.notes]
        flags += stage_start_flags(lesson, a.records)  # P2 / Q55 (a): the Q49 pattern
        return CompileResult(
            lesson=lesson, assignment=a, texts=texts, proposed_terms=proposed, dropped_terms=dropped,
            stage_drafts=drafts, problems=check_lesson(lesson, self.reader),
            similarity=self._similarity(lesson, {c.action_id for c in a.checks if c.action_id}),
            flags=flags, call_ids=list(self.call_ids), threshold=self.config.leak_threshold)

    # -- LLM calls -----------------------------------------------------------

    def _call(self, agent: str, model: type, variables: dict, ctx: dict, check) -> BaseModel:
        result: LLMResult = self.llm.call(agent, model, variables, context=ctx, check=check)
        self.call_ids += result.call_ids
        if result.value is None:
            raise CompileError(f"{agent}: no valid draft after {self.config.validation_retries + 1} tries; "
                               "nothing was written", result.problems)
        return result.value

    def _texts(self, a: Assignment, ctx: dict) -> TextsOutput:
        item_ids = [rid for rid, p in a.placements.items() if p.kind in ("brief", "start")]
        plans = {f"C{i}": plan for i, plan in enumerate(a.checks, start=1)}

        def plan_block(key: str, plan: CheckPlan) -> str:
            action = f"  action {_line(a.records[plan.action_id])[2:]}" if plan.action_id else "  action: not recorded"
            return "\n".join([f"{key}:", action, *(f"  observation {_line(a.records[r])[2:]}" for r in plan.record_ids)])

        lo, hi = self.cc.check_aliases_min, self.cc.check_aliases_max

        def check(v: TextsOutput) -> list[str]:
            p = _keys("item", [d.key for d in v.items], item_ids) + _keys("check", [d.key for d in v.checks], list(plans))
            for d in v.items:
                if d.key not in a.records or not d.neutral:
                    continue
                raw = a.records[d.key].raw_value
                if _blank(d.text):
                    p.append(f"item {d.key}: text is empty; write it, or set neutral to false")
                elif has_value(raw) and not contains_value(d.text, raw):
                    p.append(f"item {d.key}: the text must contain the raw value \"{raw}\" exactly")
            names: dict[str, str] = {}
            for d in v.checks:
                plan = plans.get(d.key)
                if plan is None:
                    continue
                stray = [r for r in d.interpretive_record_ids if r not in plan.record_ids]
                if stray:
                    p.append(f"check {d.key}: interpretive_record_ids {stray} are not this check's records {plan.record_ids}")
                kept = [r for r in plan.record_ids if r not in d.interpretive_record_ids]
                if not kept:
                    continue
                if _blank(d.name) or _blank(d.result_text):
                    p.append(f"check {d.key}: name and result_text must not be empty")
                    continue
                aliases = [x for x in d.aliases if x.strip()]
                if not lo <= len(aliases) <= hi:
                    p.append(f"check {d.key}: give {lo} to {hi} aliases, not {len(aliases)}")
                for r in kept:
                    raw = a.records[r].raw_value
                    if has_value(raw) and not contains_value(d.result_text, raw):
                        p.append(f"check {d.key}: result_text must contain {r}'s raw value \"{raw}\" exactly")
                for phrase in dict.fromkeys(x.strip().lower() for x in [d.name, *aliases]):
                    if phrase in names and names[phrase] != d.key:
                        p.append(f"checks {names[phrase]} and {d.key} both use \"{phrase}\"; each name and alias "
                                 "must belong to one check")
                    names.setdefault(phrase, d.key)
            return p

        return self._call(TEXTS_AGENT, TextsOutput, {
            "items": "\n".join(_line(a.records[r]) for r in item_ids) or "(none)",
            "checks": "\n".join(plan_block(k, plan) for k, plan in plans.items()) or "(none)",
            "aliases_min": lo, "aliases_max": hi,
        }, ctx, check)

    def _key_terms(self, a: Assignment, released: list[tuple[str, str]],
                   ctx: dict) -> tuple[list[str], list[str], list[tuple[str, str]]]:
        held = [a.records[r] for k in range(len(a.turning_points)) for r in a.ids("held", k)]
        tps = "\n".join(f"- {tp.record_id}: before: {tp.frame_before} | after: {tp.frame_after}"
                        for tp in a.turning_points)
        n = self.cc.key_terms_max

        def check(v: TermsOutput) -> list[str]:
            terms = [t.strip() for t in v.key_terms]
            p = []
            if not terms or any(not t for t in terms):
                p.append("give at least one key term, and no empty ones")
            if len(terms) > n:
                p.append(f"give at most {n} key terms, not {len(terms)}")
            if len({t.lower() for t in terms}) != len(terms):
                p.append("a key term is repeated")
            long = [t for t in terms if len(t.split()) > 4]
            if long:
                p.append(f"key terms are at most 4 words: {long}")
            return p

        out = self._call(TERMS_AGENT, TermsOutput, {
            "released": "\n".join(f"- {where}: {text}" for where, text in released) or "(none)",
            "turning_points": tps, "held_back": "\n".join(_line(r) for r in held) or "(none)",
            "max_terms": n,
        }, ctx, check)
        proposed = [t.strip() for t in out.key_terms]
        kept, dropped = [], []
        for term in proposed:
            where = next((w for w, text in released if key_terms_in(text, [term])), None)
            if where is None:
                kept.append(term)
            else:
                dropped.append((term, where))
        return proposed, kept, dropped

    def _stage(self, a: Assignment, k: int, brief: Brief, starts: dict[int, list[ReleasedItem]],
               checks: dict[int, list[tuple[RequestableCheck, CheckPlan]]], terms: list[str],
               ctx: dict) -> tuple[StageDraft, str]:
        tp = a.turning_points[k]
        own = checks.get(k, [])
        if not own:
            raise CompileError(f"stage s{k + 1} has no checks, so it can have no trigger check; "
                               f"turning point {tp.record_id}")
        own_ids = [c.check_id for c, _ in own]
        known = a.trigger_known(k)
        fixed_check = next((c.check_id for c, plan in own if plan.is_trigger), None)
        prev = a.turning_points[k - 1].sequence if k else float("-inf")
        candidates = [r for r in a.records.values()
                      if r.item_type in UNKNOWN_TRIGGER_TYPES and prev < r.sequence < tp.sequence
                      and a.placements[r.record_id].kind != "excluded"]
        cand_ids = [r.record_id for r in candidates]
        if known:
            cue = a.records.get(tp.trigger)
            trigger = f"Given. Record {tp.trigger}" + (f" ({cue.item_type.value}): {cue.content}" if cue else "")
            trigger += (f"\nTrigger check: {fixed_check} ({_check_name(own, fixed_check)})." if fixed_check else
                        "\nNo check is linked to it: choose the check of this stage whose result shows it, and "
                        "say why in trigger_reason.")
        else:
            trigger = ("Unknown: the case does not record what changed the expert's mind. Candidates "
                       "(records of this stage before the turning point):\n" + "\n".join(_line(r) for r in candidates))
        released = [f"- {i.item_id}: {i.text}" for i in brief.released]
        released += [f"- {i.item_id}: {i.text}" for j in sorted(starts) if j <= k for i in starts[j]]
        released += [f"- {c.check_id} ({c.name}): {c.result_text}"
                     for j in sorted(checks) if j < k for c, _ in checks[j]]
        alternatives = [r for r in a.records.values()
                        if r.item_type in (ItemType.alternative, ItemType.hypothesis)
                        and a.placements[r.record_id].kind != "excluded"]
        mx = self.cc.alternative_frames_max

        def check(v: StageDraft) -> list[str]:
            p = []
            for f in ("frame_before", "frame_after", "behavior_change", "survival_question", "hint_1", "hint_2", "hint_3"):
                if _blank(getattr(v, f)):
                    p.append(f"{f} must not be empty or unknown")
            frames = v.acceptable_alternative_frames
            if len(frames) > mx or any(_blank(f) for f in frames):
                p.append(f"acceptable_alternative_frames: at most {mx}, none empty")
            if known and v.trigger_record_id != tp.trigger:
                p.append(f"trigger_record_id must be the given trigger {tp.trigger}")
            if not known and v.trigger_record_id not in cand_ids:
                p.append(f"trigger_record_id must be one of the candidates {cand_ids}")
            if fixed_check and v.trigger_check_id != fixed_check:
                p.append(f"trigger_check_id must be the given trigger check {fixed_check}")
            if not fixed_check and _blank(v.trigger_reason):
                p.append("trigger_reason: say in one sentence why this record and check")
            if v.trigger_check_id not in own_ids:
                p.append(f"trigger_check_id must be one of this stage's checks {own_ids}")
            else:
                c = next(c for c, _ in own if c.check_id == v.trigger_check_id)
                if not key_terms_in(v.hint_3, [c.name, *c.aliases]):
                    p.append(f"hint_3 must point to the trigger check by name (\"{c.name}\")")
                p += [f"{h} names the trigger check; only hint_3 may" for h in ("hint_1", "hint_2")
                      if key_terms_in(getattr(v, h), [c.name])]
            for f in ("hint_1", "hint_2", "hint_3", "survival_question"):
                found = key_terms_in(getattr(v, f), terms)
                if found:
                    p.append(f"{f} uses key terms {found}; rewrite it without them")
            return p

        draft = self._call(STAGE_AGENT, StageDraft, {
            "stage_number": k + 1, "stage_count": len(a.turning_points),
            "turning_point": (f"{tp.record_id}: {tp.content}\n- frame before: {tp.frame_before}\n- trigger: {tp.trigger}"
                              f"\n- frame after: {tp.frame_after}\n- behavior change: {tp.behavior_change}"),
            "trigger": trigger,
            "checks": "\n".join(f"- {c.check_id} ({c.name}; also: {', '.join(c.aliases)}): {c.result_text}"
                                for c, _ in own),
            "released": "\n".join(released) or "(none)",
            "held_back": "\n".join(_line(a.records[r]) for r in a.ids("held", k)) or "(none)",
            "alternatives": "\n".join(_line(r) for r in alternatives) or "(none)",
            "key_terms": ", ".join(terms) or "(none)",
            "max_frames": mx,
        }, {**ctx, "stage_id": f"s{k + 1}"}, check)
        return draft, draft.trigger_check_id

    # -- assembly ------------------------------------------------------------

    def _released(self, a: Assignment, texts: dict[str, str]) -> tuple[Brief, dict[int, list[ReleasedItem]]]:
        def item(item_id: str, rid: str) -> ReleasedItem:
            r = a.records[rid]
            return ReleasedItem(item_id=item_id, text=texts[rid], source=r.source, confidence=r.confidence,
                                status=r.status, source_record_id=rid)

        brief = Brief(released=[item(f"b{n}", rid) for n, rid in enumerate(a.ids("brief"), start=1)])
        starts = {k: [item(f"s{k + 1}-{n}", rid) for n, rid in enumerate(a.ids("start", k), start=1)]
                  for k in range(len(a.turning_points)) if a.ids("start", k)}
        return brief, starts

    def _checks(self, a: Assignment, plans: dict[str, CheckPlan],
                drafts: dict[str, CheckDraft]) -> dict[int, list[tuple[RequestableCheck, CheckPlan]]]:
        out: dict[int, list[tuple[RequestableCheck, CheckPlan]]] = {}
        used: set[str] = set()
        for key, plan in plans.items():
            if not any(plan is kept for kept in a.checks):  # every record was interpretive
                continue
            d = drafts[key]
            primary = a.records[plan.record_ids[0]]
            check_id = base = f"s{plan.stage + 1}-{_slug(d.name)}"
            n = 2
            while check_id in used:
                check_id, n = f"{base}-{n}", n + 1
            used.add(check_id)
            out.setdefault(plan.stage, []).append((RequestableCheck(
                check_id=check_id, name=d.name.strip(), aliases=[x.strip() for x in d.aliases if x.strip()],
                result_text=d.result_text.strip(), source=primary.source, confidence=primary.confidence,
                source_record_id=plan.record_ids[0], more_source_record_ids=plan.record_ids[1:], is_trigger=False),
                plan))
        return out

    # -- checks and flags ----------------------------------------------------

    def _stage_flags(self, a: Assignment, k: int, d: StageDraft, trigger_check: str,
                     own: list[tuple[RequestableCheck, CheckPlan]]) -> list[str]:
        tp, sid = a.turning_points[k], f"s{k + 1}"
        out = []
        if not a.trigger_known(k):
            r = a.records[d.trigger_record_id]
            out.append(f"Stage {sid}: turning point {tp.record_id}'s trigger is unknown, so the LLM proposed it (Q30): "
                       f"trigger {r.record_id} ({r.item_type.value}) \"{r.content}\", trigger check {trigger_check}. "
                       f"Reason: {d.trigger_reason.strip()}")
        elif not any(plan.is_trigger for _, plan in own):
            out.append(f"Stage {sid}: no check is linked to the trigger cue {tp.trigger}; the LLM chose {trigger_check} "
                       f"({d.trigger_reason.strip()}). The structural checks accept it (Q48); check that it is what changed "
                       "the expert's mind.")
        for c, plan in own:
            late = [r for r in plan.record_ids if a.records[r].sequence > tp.sequence]
            if late:
                out.append(f"Check {c.check_id} ({', '.join(late)}) comes after turning point {tp.record_id} in the case, "
                           f"but the novice can ask for it before stage {sid}'s turning point. Hold it back if it gives "
                           "the turning point away.")
        if not d.frame_after_names_new_explanation:
            out.append(f"Stage {sid}: the frame after names no new explanation (Q27 c): \"{d.frame_after}\". The "
                       "classifier counts a clear drop of the frame before as reaching it (Q27 b).")
        return out

    def _similarity(self, lesson: Lesson, naming_actions: set[str]) -> list[SimilarityHit]:
        """Q21 (b): novice-visible text before a stage's reveal against the held-back records of that stage
        and later ones (the leak checker's embedding test, at leak_threshold). Key terms are left to the
        structural `key_term` check. An action that names a check is not counted: it says only that the
        check was done, which the check's name already tells the novice."""
        if self.embedder is None:
            return []
        checker = LeakChecker(LessonData.load(lesson, self.reader), self.embedder, self.config.leak_threshold)
        hits: list[SimilarityHit] = []
        for k, (wheres, texts) in enumerate(_novice_texts(lesson)):
            revealed = [s.stage_id for s in lesson.stages[:k]]
            for where, report in zip(wheres, checker.check_many(texts, revealed, allowed=[])):
                hits += [SimilarityHit(where, h.sentence, h.target, h.score) for h in report.hits
                         if h.kind == "held_back" and h.target not in naming_actions]
        return hits


def _keys(kind: str, given: list[str], expected: list[str]) -> list[str]:
    p = []
    missing = [k for k in expected if k not in given]
    unknown = [k for k in given if k not in expected]
    repeated = sorted({k for k in given if given.count(k) > 1})
    if missing:
        p.append(f"{kind} keys missing: {missing}")
    if unknown:
        p.append(f"{kind} keys {unknown} are not in the input")
    if repeated:
        p.append(f"{kind} keys repeated: {repeated}")
    return p


def _check_name(own: list[tuple[RequestableCheck, CheckPlan]], check_id: str) -> str:
    return next(c.name for c, _ in own if c.check_id == check_id)


def _novice_texts(lesson: Lesson) -> list[tuple[list[str], list[str]]]:
    """Per stage k: (where, text) of everything the novice can see before stage k's reveal that first
    appears in stage k (the brief counts for stage 1)."""
    out = []
    for k, s in enumerate(lesson.stages):
        pairs = [(f"brief {i.item_id}", i.text) for i in lesson.brief.released] if k == 0 else []
        pairs += [(f"{s.stage_id} start {i.item_id}", i.text) for i in s.released_at_start]
        for c in s.requestable_checks:
            pairs += [(f"check {c.check_id} name", c.name), (f"check {c.check_id} result", c.result_text)]
        pairs += [(f"{s.stage_id} hint {n}", s.hint_ladder.text(n)) for n in (1, 2, 3)]
        pairs.append((f"{s.stage_id} survival question", s.rubric.survival_question))
        out.append(([w for w, _ in pairs], [t for _, t in pairs]))
    return out


# ---------------------------------------------------------------------------
# Report
# ---------------------------------------------------------------------------


def _cell(text: str, limit: int | None = None) -> str:
    text = " ".join(str(text).split()).replace("|", "\\|")
    return text if limit is None or len(text) <= limit else text[: limit - 1] + "…"


def _yes(flag: bool) -> str:
    return "yes" if flag else "no"


def format_compile_report(result: CompileResult, lesson_path: str | None = None) -> str:
    """The compile report in markdown: flags for the reviewer first, then the checks, key terms, the
    assignment of every record and every draft."""
    L, a = result.lesson, result.assignment
    item_of = {i.source_record_id: i.item_id for i in L.brief.released}
    item_of |= {i.source_record_id: i.item_id for s in L.stages for i in s.released_at_start}
    item_of |= {rid: c.check_id for s in L.stages for c in s.requestable_checks for rid in c.source_record_ids}
    out = [f"# Compile report: {L.lesson_id}", ""]
    where = f" Lesson file: `{lesson_path}`." if lesson_path else ""
    out += [f"Case `{L.case_id}`: {len(a.records)} records, {len(L.stages)} stage(s).{where} Version {L.version}, "
            f"reviewed: {str(L.reviewed).lower()}. LLM calls: {len(result.call_ids)}"
            + (f" (llm_calls IDs {min(result.call_ids)}-{max(result.call_ids)})." if result.call_ids else "."), ""]

    out += ["## For the reviewer", ""]
    out += [f"- {f}" for f in result.flags] or ["- Nothing flagged."]
    out += ["", "## Structural checks", ""]
    out += [f"- {p}" for p in result.problems] or ["- All pass."]
    out += ["", f"## Similar to held-back records (Q21 b, leak_threshold {result.threshold:.2f})", ""]
    if result.similarity:
        out += [("Each sentence below is shown before its stage's reveal and is at least this similar to a "
                 "held-back record of that stage or a later one (an action that names a check is not counted). "
                 "Reword it, or accept it."), "",
                "| Where | Sentence | Held-back record | Score |", "| --- | --- | --- | ---: |"]
        out += [f"| {h.where} | {_cell(h.sentence)} | {h.record_id}: {_cell(a.records[h.record_id].content, 80)} "
                f"| {h.score:.2f} |" for h in result.similarity]
    else:
        out.append("- None.")
    out += ["", "## Key terms", "", f"- Kept ({len(L.key_terms)}): " + (", ".join(L.key_terms) or "none")]
    out += [f"- Dropped, in released text: {t} ({w})" for t, w in result.dropped_terms]

    out += ["", "## Assignment", "", "| Record | Type | Placement | Stage | Lesson | Why | Content |",
            "| --- | --- | --- | --- | --- | --- | --- |"]
    for rid, p in a.placements.items():
        r = a.records[rid]
        stage = f"s{p.stage + 1}" if p.stage is not None else ""
        out.append(f"| {rid} | {r.item_type.value} | {p.kind} | {stage} | {item_of.get(rid, '')} | {_cell(p.reason, 90)} "
                   f"| {_cell(r.content, 80)} |")

    out += ["", "## Drafts", "", "### Brief", "", "| Item | Record | Text |", "| --- | --- | --- |"]
    out += [f"| {i.item_id} | {i.source_record_id} | {_cell(i.text)} |" for i in L.brief.released]
    for s, d in zip(L.stages, result.stage_drafts):
        out += ["", f"### Stage {s.stage_id} (turning point {s.turning_point_record_id})", ""]
        if s.released_at_start:
            out += ["Released at the start:", ""]
            out += [f"- {i.item_id} ({i.source_record_id}): {i.text}" for i in s.released_at_start]
            out.append("")
        out += ["| Check | Records | Name | Aliases | Result | Trigger |", "| --- | --- | --- | --- | --- | --- |"]
        out += [f"| {c.check_id} | {', '.join(c.source_record_ids)} | {_cell(c.name)} | {_cell('; '.join(c.aliases))} "
                f"| {_cell(c.result_text)} | {'yes' if c.is_trigger else ''} |" for c in s.requestable_checks]
        rb = s.rubric
        out += ["", f"- Frame before: {rb.frame_before}", f"- Trigger record: {rb.trigger_record_id}",
                f"- Frame after: {rb.frame_after} (names a new explanation: {_yes(d.frame_after_names_new_explanation)})",
                f"- Behavior change: {rb.behavior_change}",
                "- Acceptable alternative frames: " + ("; ".join(rb.acceptable_alternative_frames) or "none"),
                f"- Survival question: {rb.survival_question}",
                *(f"- Hint {n}: {s.hint_ladder.text(n)}" for n in (1, 2, 3))]
        if d.trigger_reason.strip():
            out.append(f"- Trigger reason (LLM): {d.trigger_reason.strip()}")
        out.append(f"- Held back ({len(s.held_back_record_ids)}): {', '.join(s.held_back_record_ids)}")
    c = L.closing
    out += ["", "### Closing", "", f"- Outcomes: {', '.join(c.outcome_ids) or 'none'}",
            f"- Open questions: {', '.join(c.open_question_ids) or 'none'}",
            f"- Reflections: {', '.join(c.reflection_ids) or 'none'}",
            f"- Excluded ({len(L.excluded)}): {', '.join(e.record_id for e in L.excluded) or 'none'}"]
    return "\n".join(out) + "\n"
