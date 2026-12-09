"""Command-line interface for the capture agent.

C2 adds `ingest` and `costs`; C5 adds questions, answer, show, gaps, trace, link, export.
"""

from __future__ import annotations

from enum import StrEnum
from pathlib import Path

import typer

from capture.runtime import build_capture
from core.costs import cost_report, format_cost_report
from core.render import render_records

app = typer.Typer(no_args_is_help=True, add_completion=False, help="Capture engineering expertise from experts.")


class IngestKind(StrEnum):
    document = "document"
    transcript = "transcript"


@app.callback()
def main() -> None:
    """Capture agent commands."""


@app.command()
def ingest(
    file: Path = typer.Argument(..., exists=True, dir_okay=False, help="Text or Markdown file to ingest."),
    case: str = typer.Option(..., "--case", help="Case ID the input belongs to."),
    kind: IngestKind = typer.Option(IngestKind.document, "--kind"),
    db: str = typer.Option(None, "--db", help="Override the capture.db path from config/capture.yaml."),
) -> None:
    """Extract records from a document or interview transcript and merge them into a case."""
    capture = build_capture(db)
    result = capture.pipeline.ingest(case, file.read_text(encoding="utf-8"), kind.value, source_path=str(file))
    store = capture.store
    typer.echo(f"Input {result.input_id}: {result.chunks} chunk(s), {len(result.created)} records created, "
               f"{len(result.rejected)} rejected, {len(result.disputed)} marked disputed, "
               f"{result.failed_chunks} chunk(s) failed extraction.")
    summary = store.get_summary(case)
    typer.echo(f"\nCase summary (version {summary.version if summary else 0}):")
    typer.echo(summary.text if summary else "(none)")
    typer.echo("\nTimeline:")
    typer.echo(render_records(store.get_case_records(case), result.created))
    typer.echo("\nCost of this input:")
    typer.echo(format_cost_report(cost_report(store.conn, capture.models, input_id=result.input_id)))


@app.command()
def costs(
    case: str = typer.Option(None, "--case", help="Only calls for this case."),
    db: str = typer.Option(None, "--db"),
) -> None:
    """Token and cost totals from llm_calls."""
    capture = build_capture(db)
    typer.echo(format_cost_report(cost_report(capture.store.conn, capture.models, case_id=case)))
