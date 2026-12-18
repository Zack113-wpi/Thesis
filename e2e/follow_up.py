"""P4 (Q51 a): `e2e follow-up <run>`: the novices' "not recorded" requests go back to the expert.

After a finished set of sessions:

1. export  -- `tutor requests` on the set's sessions: the requests grouped (tutor/requests.py), written to
              `requests_<n>.json` in the run folder. No LLM calls (embeddings, cached in tutor.db).
2. capture -- `capture requests` adds the file to the run's capture.db (one `novice_request` gap per
              group); one follow-up round (`capture questions --new-round --requests-only`) asks about
              those gaps only; the synthetic expert answers each question as in the C6 harness (a passage
              of the full story, or "I don't recall that."), and the answers are merged. The answer key's
              recovery is measured before and after.
3. compile -- T6's compiler compiles the case again. The lesson file becomes the next version, not
              reviewed; the previous file is kept as `lesson_v<n>/<lesson>.json`, with the compile report
              `compile_report_v<n>.md` and a record-by-record diff `lesson_diff_v<a>_v<b>.md`. The
              compiler starts from the case, so hand edits made in review are not carried over: the diff
              shows them.

Then the finished set is kept (as `resume --new-sessions` does) and the review is cleared: the run stops
for review, and `e2e resume` runs a new set of sessions on the new version.

`e2e follow-up --recompile` compiles the last round's lesson again, before any session ran on it (after a
compiler change: Q58 a). The superseded lesson, compile report and diff move to `superseded_v<n>_<k>/`. Each step is recorded in
run.json as it finishes, so a follow-up that stops part way carries on where it stopped.
"""

from __future__ import annotations

import dataclasses
import shutil
from collections.abc import Callable
from pathlib import Path

from capture.harness import (
    PassageSelector,
    SyntheticExpert,
    load_scenario,
    measure_recovery,
)
from capture.runtime import CaptureApp
from capture.schema import NONE, GapRule
from core.config import REPO_ROOT
from core.handoff import dump_requests
from e2e.pipeline import (
    CompilePhase,
    E2EError,
    Factories,
    FollowUpPhase,
    FollowUpQA,
    Run,
    SupersededCompile,
    new_session_set,
    now_iso,
    shown,
)
from tutor.compiler import CompileError, LessonCompiler, format_compile_report
from tutor.lesson import load_lesson, save_lesson
from tutor.lesson_diff import diff_lessons
from tutor.requests import NoRequestsError, export_requests


def _capture_calls(app: CaptureApp) -> int:
    return app.store.conn.execute("SELECT COALESCE(MAX(call_id), 0) FROM llm_calls").fetchone()[0]


def _scenario(run: Run):
    path = Path(run.state.scenario)
    return load_scenario(path if path.is_absolute() else REPO_ROOT / path)


def group_key(fingerprint: str) -> str:
    """The request group a novice_request gap is about: the last part of its fingerprint."""
    return fingerprint.rsplit(":", 1)[-1]


# ---------------------------------------------------------------------------
# Steps
# ---------------------------------------------------------------------------


def _start(run: Run, factories: Factories, log: Callable[[str], None]) -> FollowUpPhase:
    s = run.state
    if s.sims is None or not s.sims.finished:
        raise E2EError("A follow-up round needs a finished set of sessions; finish this one with `e2e resume`.")
    lesson = load_lesson(run.lesson_path)
    sessions = [x.session_id for x in s.sims.sessions]
    number = len(s.follow_ups) + 1
    tutor = factories.tutor(run.tutor_db, run.capture_db)
    try:
        first = tutor.store.last_call_id()
        try:
            data = export_requests(tutor.store.conn, lesson, tutor.embedder, tutor.config.request_group_threshold,
                                   sessions)
        except NoRequestsError as e:
            raise E2EError(f"Nothing to send back: {e}.") from e
    finally:
        tutor.store.conn.close()
        tutor.reader.close()
    path = run.folder / f"requests_{number}.json"
    path.write_text(dump_requests(data), encoding="utf-8")
    phase = FollowUpPhase(number=number, after_set=len(s.earlier_sims) + 1, lesson_version_before=lesson.version,
                          started=now_iso(), sessions=sessions, requests_file=path.name, groups=len(data.groups),
                          requests=sum(g.times for g in data.groups), tutor_first_call_id=first)
    s.follow_ups.append(phase)
    run.save()
    log(f"follow-up {number}: {phase.requests} 'not recorded' request(s) of set {phase.after_set} in "
        f"{phase.groups} group(s) -> {shown(path)}")
    return phase


def _capture(run: Run, phase: FollowUpPhase, factories: Factories, log: Callable[[str], None]) -> None:
    case = run.state.case_id
    scenario = _scenario(run)
    app = factories.capture(run.capture_db)
    try:
        cfg = app.config.harness
        embedder = factories.harness_embedder(app)
        first_input = app.store.get_inputs(case)[0].input_id

        if not phase.input_id:
            phase.capture_first_call_id = _capture_calls(app)
            before = measure_recovery(app, scenario, embedder, cfg, first_input)
            phase.hidden_items = len(before)
            phase.recovered_before = [i.item_id for i in before if i.recovered]
            added = app.pipeline.add_requests(case, (run.folder / phase.requests_file).read_text(encoding="utf-8"),
                                              source_path=shown(run.folder / phase.requests_file))
            phase.input_id = added.input_id
            phase.gaps_opened = [g for g in added.gaps.opened
                                 if app.store.get_gap(g).rule == GapRule.novice_request]
            run.save()
            log(f"  capture: input {added.input_id}, {len(phase.gaps_opened)} novice_request gap(s) opened")

        if not phase.round_done:
            result = app.pipeline.follow_up_round(case)
            qrun = result.questions
            rnd = qrun.round
            for q in rnd.questions if rnd else []:
                gap = app.store.get_gap(q.gap_id)
                phase.questions.append(FollowUpQA(question_id=q.question_id, gap_id=q.gap_id,
                                                  group_key=group_key(gap.fingerprint), question=q.text))
            phase.rejected_questions = len(rnd.rejected) if rnd else 0
            phase.skipped = qrun.skipped if qrun.skipped != NONE else ("question writer failed" if qrun.failed else "")
            phase.round_done = True
            run.save()
            log(f"  follow-up round: {len(phase.questions)} question(s)"
                + (f" ({phase.skipped})" if phase.skipped else ""))

        waiting = [qa for qa in phase.questions if not qa.answered]
        if waiting:
            selector = PassageSelector(app.llm, scenario.story.passages) if cfg.matcher == "llm" else None
            expert = SyntheticExpert(scenario.story.passages, embedder, cfg.expert_match_threshold, selector)
            for qa in waiting:
                ans = expert.answer(qa.question)
                res = app.pipeline.answer(case, qa.question_id, ans.text, source_path=f"harness:{ans.passage_id}")
                qa.passage_id, qa.input_id, qa.created, qa.answered = ans.passage_id, res.input_id, res.created, True
                run.save()
                log(f"  {qa.question_id} [{qa.group_key}] -> {ans.passage_id}: {len(res.created)} record(s)")

        after = measure_recovery(app, scenario, embedder, cfg, first_input)
        phase.recovered_after = [i.item_id for i in after if i.recovered]
        phase.capture_last_call_id = _capture_calls(app)
        run.save()
        log(f"  recovered: {len(phase.recovered_before)} -> {len(phase.recovered_after)} of {phase.hidden_items}")
    finally:
        app.store.conn.close()


def _recompile(run: Run, phase: FollowUpPhase, factories: Factories, log: Callable[[str], None]) -> None:
    s = run.state
    kept = run.folder / f"lesson_v{phase.lesson_version_before}" / run.lesson_path.name  # load_lesson wants the id
    if not kept.exists():
        kept.parent.mkdir(exist_ok=True)
        shutil.copyfile(run.lesson_path, kept)
    phase.previous_lesson = kept.relative_to(run.folder).as_posix()
    old = load_lesson(kept)
    tutor = factories.tutor(run.tutor_db, run.capture_db)
    try:
        first = tutor.store.last_call_id()
        try:
            result = LessonCompiler(tutor.llm, tutor.reader, tutor.config, tutor.embedder).compile(
                s.case_id, s.lesson_id)
        except CompileError as e:
            problems = "; ".join(str(p) for p in e.problems)
            phase.compile = CompilePhase(finished=now_iso(), first_call_id=first,
                                         last_call_id=tutor.store.last_call_id(),
                                         error=f"{e}" + (f" ({problems})" if problems else ""))
            run.save()
            raise E2EError(f"The recompile stopped, the lesson is unchanged: {phase.compile.error}. "
                           f"Run `e2e follow-up {shown(run.folder)}` again to retry it.") from e
        lesson = result.lesson.model_copy(update={"version": phase.lesson_version_before + 1, "reviewed": False})
        result = dataclasses.replace(result, lesson=lesson)
        save_lesson(lesson, run.lesson_path)
        report = f"compile_report_v{lesson.version}.md"
        (run.folder / report).write_text(format_compile_report(result, shown(run.lesson_path)), encoding="utf-8")
        records = {r.record_id: r for r in tutor.reader.get_timeline(s.case_id)}
        diff = f"lesson_diff_v{old.version}_v{lesson.version}.md"
        (run.folder / diff).write_text(diff_lessons(old, lesson, records), encoding="utf-8")
        phase.compile = CompilePhase(
            finished=now_iso(), first_call_id=first, last_call_id=tutor.store.last_call_id(),
            stages=len(lesson.stages), checks=sum(len(st.requestable_checks) for st in lesson.stages),
            problems=len(result.problems), flags=len(result.flags))
        phase.compile_report, phase.lesson_diff = report, diff
        run.save()
        log(f"  recompile: {lesson.lesson_id} v{lesson.version}, {phase.compile.stages} stage(s), "
            f"{phase.compile.checks} checks, {phase.compile.problems} structural problem(s), "
            f"{phase.compile.flags} flag(s); v{old.version} kept as {phase.previous_lesson}")
    finally:
        tutor.store.conn.close()
        tutor.reader.close()


# ---------------------------------------------------------------------------
# The step
# ---------------------------------------------------------------------------


def follow_up(run: Run, factories: Factories, log: Callable[[str], None] = print) -> FollowUpPhase:
    """Run (or carry on) a follow-up round. Afterwards the run waits for the review of the new version."""
    s = run.state
    phase = s.follow_ups[-1] if s.follow_ups and not s.follow_ups[-1].finished else None
    if phase is None:
        phase = _start(run, factories, log)
    if not phase.capture_last_call_id:
        _capture(run, phase, factories, log)
    if phase.compile is None or phase.compile.error:
        _recompile(run, phase, factories, log)
    if s.sims is not None:  # keep the set; the new version needs a review and a new set
        new_session_set(run)
    phase.finished = now_iso()
    run.save()
    return phase


def recompile(run: Run, factories: Factories, reason: str = "",
              log: Callable[[str], None] = print) -> FollowUpPhase:
    """Compile the last follow-up round's lesson again; refused once a session has run on it."""
    s = run.state
    if not s.follow_ups or not s.follow_ups[-1].finished:
        raise E2EError("No finished follow-up round to recompile; run `e2e follow-up` first.")
    if s.sims is not None:
        raise E2EError("Sessions have run on the follow-up's lesson, so it can't be replaced; start a new "
                       "follow-up round after this set instead.")
    phase = s.follow_ups[-1]
    if phase.compile is not None and not phase.compile.error:
        version = phase.lesson_version_before + 1
        folder = run.folder / f"superseded_v{version}_{len(phase.superseded) + 1}"
        folder.mkdir()
        shutil.copyfile(run.lesson_path, folder / run.lesson_path.name)
        for name in (phase.compile_report, phase.lesson_diff):
            if name and (run.folder / name).exists():
                shutil.move(run.folder / name, folder / name)
        phase.superseded.append(SupersededCompile(compile=phase.compile, folder=folder.name, reason=reason))
        log(f"follow-up {phase.number}: v{version} as compiled before moved to {folder.name}/")
    phase.compile = None
    s.review = None
    run.save()
    _recompile(run, phase, factories, log)
    return phase


def follow_up_instructions(run: Run, phase: FollowUpPhase) -> str:
    lesson = load_lesson(run.lesson_path)
    changed = (f"What changed since v{phase.lesson_version_before} (which is kept as {phase.previous_lesson}): "
               f"{shown(run.folder / phase.lesson_diff)}")
    edits = ("The compiler starts from the case, so edits you made in the last review are not in the new "
             "version; the diff shows them.")
    return "\n".join([
        f"Follow-up {phase.number} done: {shown(run.lesson_path)} is now v{lesson.version} (not reviewed).",
        changed, edits])
