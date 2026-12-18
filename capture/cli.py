"""Command-line interface for the capture agent.

    capture ingest <file> --case <id> --kind document|transcript
    capture questions --case <id> [--new-round] [--requests-only]
    capture answer --case <id> --question <qid> "<text>"   (or --file <path>)
    capture requests --case <id> --file <requests.json>   (P4: the novices' "not recorded" requests)
    capture show --case <id>
    capture gaps --case <id> [--state open|asked|answered]
    capture trace --record <record_id>
    capture link --case <id>
    capture export --case <id> [--out <file>]
    capture costs [--case <id>]
    capture load-case <case file>   (a hand-built case through Merge, e.g. the T1 fixture)

Every command takes --db to use another database than config/capture.yaml's.
"""

from __future__ import annotations

import json
from enum import StrEnum
from pathlib import Path

import typer
from pydantic import ValidationError

from capture.fixtures import CaseFileError, load_case_file, load_case_set
from capture.runtime import CaptureApp, build_capture
from capture.views import export_case, gaps_text, questions_text, show_text, trace_text
from core.costs import cost_report, format_cost_report
from core.render import render_record, render_records

app = typer.Typer(no_args_is_help=True, add_completion=False, help="Capture engineering expertise from experts.")

DB_OPTION = typer.Option(None, "--db", help="Override the capture.db path from config/capture.yaml.")


class IngestKind(StrEnum):
    document = "document"
    transcript = "transcript"


class GapStateOption(StrEnum):
    open = "open"
    asked = "asked"
    answered = "answered"


def _build(db: str | None) -> CaptureApp:
    return build_capture(db)


def _fail(message: str) -> None:
    typer.echo(message, err=True)
    raise typer.Exit(code=1)


def _gap_update_line(update) -> str:
    return (f"Gaps: {len(update.opened)} opened, {len(update.resolved)} closed by this input, "
            f"{len(update.still_firing)} already known.")


def _cost(capture: CaptureApp, input_id: str | None = None, after_call_id: int | None = None) -> str:
    return format_cost_report(cost_report(capture.store.conn, capture.models, input_id=input_id,
                                          after_call_id=after_call_id))


def _last_call_id(capture: CaptureApp) -> int:
    return capture.store.conn.execute("SELECT COALESCE(MAX(call_id), 0) FROM llm_calls").fetchone()[0]


@app.callback()
def main() -> None:
    """Capture agent commands."""


@app.command()
def ingest(
    file: Path = typer.Argument(..., exists=True, dir_okay=False, help="Text or Markdown file to ingest."),
    case: str = typer.Option(..., "--case", help="Case ID the input belongs to."),
    kind: IngestKind = typer.Option(IngestKind.document, "--kind"),
    db: str = DB_OPTION,
) -> None:
    """Extract records from a document or interview transcript and merge them into a case."""
    capture = _build(db)
    result = capture.pipeline.ingest(case, file.read_text(encoding="utf-8"), kind.value, source_path=str(file))
    store = capture.store
    typer.echo(f"Input {result.input_id}: {result.chunks} chunk(s), {len(result.created)} records created, "
               f"{len(result.rejected)} rejected, {len(result.disputed)} marked disputed, "
               f"{result.failed_chunks} chunk(s) failed extraction.")
    typer.echo(_gap_update_line(result.gaps))
    summary = store.get_summary(case)
    typer.echo(f"\nCase summary (version {summary.version if summary else 0}):")
    typer.echo(summary.text if summary else "(none)")
    typer.echo("\nTimeline:")
    typer.echo(render_records(store.get_case_records(case), result.created, store.confirmed_record_ids(case)))
    typer.echo("\nCost of this input:")
    typer.echo(_cost(capture, input_id=result.input_id))


@app.command()
def questions(
    case: str = typer.Option(..., "--case"),
    new_round: bool = typer.Option(False, "--new-round", help="Write a new round even if questions are waiting."),
    requests_only: bool = typer.Option(False, "--requests-only",
                                       help="P4: a round from the novices' requests only (novice_request gaps)."),
    db: str = DB_OPTION,
) -> None:
    """Show the questions waiting for the expert, or write the next round if there are none."""
    capture = _build(db)
    if not capture.store.get_case_records(case):
        _fail(f"Case {case!r} has no records yet; ingest a document or transcript first.")
    pending = capture.pipeline.pending_questions(case)
    if pending and not new_round:
        typer.echo(f"{len(pending)} question(s) waiting for an answer (use --new-round to write more):\n")
        typer.echo(questions_text(capture.store, pending))
        typer.echo(f"\nAnswer with: capture answer --case {case} --question <id> \"<answer>\"")
        return

    start = _last_call_id(capture)
    result = capture.pipeline.follow_up_round(case) if requests_only else capture.pipeline.new_round(case)
    tp = result.turning_points
    if tp is None:
        typer.echo("Follow-up round from the novices' requests (no turning-point detector).")
    elif tp.skipped != "none":
        typer.echo(f"Turning-point detector: skipped ({tp.skipped}).")
    elif tp.failed:
        typer.echo("Turning-point detector: failed twice (see llm_calls).")
    else:
        typer.echo(f"Turning-point detector: {len(tp.created)} proposed and stored as needs_confirmation"
                   f"{' (' + ', '.join(tp.created) + ')' if tp.created else ''}, {len(tp.rejected)} rejected.")
        for rej in tp.rejected:
            typer.echo(f"    rejected ({rej.reason}): {rej.proposal['content']}")
    typer.echo(_gap_update_line(result.gaps))

    run = result.questions
    if run.skipped != "none":
        typer.echo(f"\nNo questions: {run.skipped}.")
    elif run.failed:
        typer.echo("\nQuestion writer failed twice (see llm_calls); no questions this round.")
    else:
        rnd = run.round
        typer.echo(f"\nRound {rnd.round}: {len(rnd.questions)} question(s).\n")
        typer.echo(questions_text(capture.store, rnd.questions))
        if rnd.flags:
            typer.echo("\nRecords flagged as too vague:")
            for f in rnd.flags:
                typer.echo(f"    {f.record_id}: {f.reason}")
        if rnd.rejected:
            typer.echo("\nProposals dropped by the checks:")
            for rej in rnd.rejected:
                typer.echo(f"    {rej.reason}: {rej.proposal}")
        if rnd.questions:
            typer.echo(f"\nAnswer with: capture answer --case {case} --question <id> \"<answer>\"")
    typer.echo("\nCost of this round:")
    typer.echo(_cost(capture, after_call_id=start))


@app.command()
def answer(
    text: str = typer.Argument(None, help="The expert's answer (or use --file)."),
    case: str = typer.Option(..., "--case"),
    question: str = typer.Option(..., "--question", help="Question ID, like Q3."),
    file: Path = typer.Option(None, "--file", exists=True, dir_okay=False, help="Read the answer from a file."),
    db: str = DB_OPTION,
) -> None:
    """Record the expert's answer to a question and merge what it adds."""
    if (text is None) == (file is None):
        _fail("Give the answer either as text or with --file, not both.")
    body = file.read_text(encoding="utf-8") if file else text
    if not body.strip():
        _fail("The answer is empty.")
    capture = _build(db)
    store = capture.store
    q = store.get_question(question)
    if q is None or q.case_id != case:
        _fail(f"{question!r} is not a question in case {case!r}.")
    if store.answer_inputs(question):
        typer.echo(f"Note: {question} already has an answer; this one is added to it.")
    result = capture.pipeline.answer(case, question, body, source_path=str(file) if file else "none")
    gap = store.get_gap(q.gap_id)
    typer.echo(f"Input {result.input_id} answers {question}: {len(result.created)} records created, "
               f"{len(result.rejected)} rejected, {len(result.disputed)} marked disputed, "
               f"{result.failed_chunks} chunk(s) failed extraction.")
    typer.echo(f"Gap {gap.gap_id} ({gap.rule.value}) is now {gap.state.value}.")
    for c in result.confirmations:
        outcome = c.get("applied") or f"dropped: {c['dropped']}"
        typer.echo(f"Expert verdict on {c['record_id']}: {c['verdict']} ({outcome}).")
    typer.echo(_gap_update_line(result.gaps))
    records = store.get_case_records(case)
    new = [r for r in records if r.record_id in set(result.created)]
    if new:
        typer.echo("\nNew records (numbered by timeline position):")
        position = {r.record_id: i for i, r in enumerate(records, start=1)}
        confirmed = store.confirmed_record_ids(case)
        for r in new:
            typer.echo(render_record(position[r.record_id], r, confirmed=r.record_id in confirmed))
    typer.echo("\nCost of this answer:")
    typer.echo(_cost(capture, input_id=result.input_id))


@app.command()
def requests(
    case: str = typer.Option(..., "--case", help="Case ID the requests are about."),
    file: Path = typer.Option(..., "--file", exists=True, dir_okay=False,
                              help="The file `tutor requests` wrote."),
    db: str = DB_OPTION,
) -> None:
    """Store the novices' "not recorded" requests (P4, Q51 a) and open a novice_request gap for each
    request group not already asked. No records are written and no LLM is called."""
    capture = _build(db)
    try:
        result = capture.pipeline.add_requests(case, file.read_text(encoding="utf-8"), source_path=str(file))
    except ValidationError as e:
        _fail(f"{file} is not a novice-requests file: {e.error_count()} problem(s); first: {e.errors()[0]['msg']}")
    except ValueError as e:
        _fail(str(e))
    typer.echo(f"Input {result.input_id}: {result.groups} request group(s), {result.requests} request(s).")
    typer.echo(_gap_update_line(result.gaps))
    for gap in (capture.store.get_gap(g) for g in result.gaps.opened):
        typer.echo(f"  {gap.gap_id} [{','.join(gap.record_ids) or 'case'}] {gap.description}")
    typer.echo(f"\nAsk them with: capture questions --case {case} --new-round --requests-only")


@app.command()
def show(case: str = typer.Option(..., "--case"), db: str = DB_OPTION) -> None:
    """Case summary and the ordered timeline with sources, statuses and relations."""
    typer.echo(show_text(_build(db).store, case))


@app.command()
def gaps(
    case: str = typer.Option(..., "--case"),
    state: list[GapStateOption] = typer.Option(None, "--state", help="Only gaps in this state (repeatable)."),
    db: str = DB_OPTION,
) -> None:
    """The case's gaps with their state and the questions asked about them."""
    states = {s.value for s in state} if state else None
    typer.echo(gaps_text(_build(db).store, case, states))


@app.command()
def trace(record: str = typer.Option(..., "--record", help="Record ID, like R12."), db: str = DB_OPTION) -> None:
    """Where a record came from: its input, the LLM call that proposed it, and Merge's decisions."""
    capture = _build(db)
    typer.echo(trace_text(capture.store, capture.call_log, record))


@app.command()
def link(case: str = typer.Option(..., "--case"), db: str = DB_OPTION) -> None:
    """Propose similar_to / differs_from links to turning points in similar cases."""
    capture = _build(db)
    start = _last_call_id(capture)
    run = capture.linker.run(case)
    if run.similar_cases:
        typer.echo("Most similar cases: " + ", ".join(f"{c} ({s:.2f})" for c, s in run.similar_cases))
    if run.skipped != "none":
        typer.echo(f"No links: {run.skipped}.")
        return
    if run.failed:
        _fail("The case linker failed twice (see llm_calls).")
    relations = {r.relation_id: r for r in capture.store.get_relations()}
    typer.echo(f"{len(run.result.relation_ids)} link(s) added:")
    for rel_id in run.result.relation_ids:
        r = relations[rel_id]
        typer.echo(f"    {r.source_record_id} {r.type.value} {r.target_id}: {r.note}")
    for rej in run.result.rejected:
        typer.echo(f"    dropped ({rej.reason}): {rej.proposal}")
    typer.echo("\nCost:")
    typer.echo(_cost(capture, after_call_id=start))


@app.command()
def export(
    case: str = typer.Option(..., "--case"),
    out: Path = typer.Option(None, "--out", dir_okay=False, help="Write to this file instead of stdout."),
    db: str = DB_OPTION,
) -> None:
    """The whole case as JSON: records, inputs, gaps, questions, proposals, summaries, merge log."""
    data = export_case(_build(db).store, case)
    if not data["records"] and not data["inputs"]:
        _fail(f"No case {case!r} in this database.")
    text = json.dumps(data, indent=2, ensure_ascii=False)
    if out:
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(text + "\n", encoding="utf-8")
        typer.echo(f"Wrote {out} ({len(data['records'])} records).")
    else:
        typer.echo(text)


@app.command()
def costs(case: str = typer.Option(None, "--case", help="Only calls for this case."), db: str = DB_OPTION) -> None:
    """Token and cost totals from llm_calls."""
    capture = _build(db)
    typer.echo(format_cost_report(cost_report(capture.store.conn, capture.models, case_id=case)))


@app.command("load-case")
def load_case(
    file: Path = typer.Argument(..., exists=True, dir_okay=False, help="A case file (YAML) of hand-built records."),
    db: str = DB_OPTION,
) -> None:
    """Load a hand-built case through Merge. Use a fresh database: record IDs are given in order, and a
    lesson built on the case refers to them."""
    capture = _build(db)
    try:
        loaded = load_case_file(capture.store, capture.merge, file)
    except CaseFileError as exc:
        _fail(str(exc))
    ids = list(loaded.temp_ids.values())
    typer.echo(f"Loaded case {loaded.case_id}: {len(ids)} records ({ids[0]}–{ids[-1]}) "
               f"from {len(loaded.input_ids)} input(s).")


@app.command("load-case-set")
def load_case_set_command(
    file: Path = typer.Argument(..., exists=True, dir_okay=False,
                                help="A case set (YAML): case files in load order, then cross-case links."),
    db: str = DB_OPTION,
) -> None:
    """Load a set of hand-built cases through Merge, in order, then the links between their turning
    points (T7). Use a fresh database: record IDs are given in load order."""
    capture = _build(db)
    try:
        loaded = load_case_set(capture.store, capture.merge, file)
    except CaseFileError as exc:
        _fail(str(exc))
    for case in loaded.cases:
        ids = list(case.temp_ids.values())
        typer.echo(f"Loaded case {case.case_id}: {len(ids)} records ({ids[0]}–{ids[-1]}).")
    typer.echo(f"Added {len(loaded.relation_ids)} cross-case link(s).")


if __name__ == "__main__":
    app()
