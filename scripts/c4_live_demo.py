"""C4 live demo: the specialists on a copy of the C2 demo case (press4), plus a second case for the linker.

Needs data/db/c2_demo.db from the C2 run (see reports/c2_2026-12-09.md). Costs about $0.08.

    PYTHONPATH=. python scripts/c4_live_demo.py /tmp/c4_demo.db
"""
import shutil
import sys
from collections import Counter

from capture.runtime import build_capture
from capture.supervisor import render_gaps
from core.config import REPO_ROOT
from core.costs import cost_report, format_cost_report
from core.render import render_record

db = sys.argv[1]
shutil.copy(REPO_ROOT / "data/db/c2_demo.db", db)
app = build_capture(db)
start = app.store.conn.execute("SELECT COALESCE(MAX(call_id), 0) FROM llm_calls").fetchone()[0]
case = "press4"


def section(title):
    print(f"\n{'=' * 8} {title} {'=' * 8}")


section("1. gaps before the specialists (Q17 applied)")
app.supervisor.update_gaps(case)
gaps = app.store.list_gaps(case)
print(Counter(g.rule.value for g in gaps))

section("2. turning-point detector")
existing = [r for r in app.store.get_case_records(case) if r.item_type == "turning_point"]
print("turning points already in the case:")
for r in existing:
    print(render_record(0, r))
run = app.turning_points.run(case)
print(f"\nskipped={run.skipped} failed={run.failed} created={run.created} disputed={run.disputed}")
for p in app.store.get_proposals(case, "turning_point"):
    print(f"- {p.outcome.value} {p.result_id} {'' if p.reason == 'none' else '(' + p.reason + ')'}")
    for k in ("content", "frame_before", "trigger", "frame_after", "behavior_change", "event_time", "rationale"):
        print(f"    {k}: {p.payload[k]}")
for rid in run.created:
    r = app.store.get_record(rid)
    timeline = app.store.get_case_records(case)
    i = [x.record_id for x in timeline].index(rid)
    print(f"\nplaced between {timeline[i - 1].record_id} and {timeline[i + 1].record_id if i + 1 < len(timeline) else 'end'}:")
    print(render_record(i + 1, r))

section("3. gaps after the detector")
upd = app.supervisor.update_gaps(case)
print(f"opened {upd.opened}, resolved {upd.resolved}")
open_gaps = app.supervisor.open_gaps(case)
print(Counter(g.rule.value for g in open_gaps))

section("4. question writer, round 1")
qrun = app.question_writer.run(case)
print(f"skipped={qrun.skipped} failed={qrun.failed}")
if qrun.round:
    for q in qrun.round.questions:
        g = app.store.get_gap(q.gap_id)
        print(f"{q.rank}. [{q.question_id} -> {g.gap_id} {g.rule.value}] {q.text}")
        print(f"      gap: {g.description}")
    print("vague-record flags:")
    for f in qrun.round.flags:
        print(f"  {f.record_id}: {f.reason}  | record: {app.store.get_record(f.record_id).content}")
    print("rejected proposals:")
    for rej in qrun.round.rejected:
        print(f"  {rej.reason}: {rej.proposal}")

section("5. second case for the linker: molder7 (live extract + summary)")
text = (REPO_ROOT / "data/inputs/sample_molder_report.md").read_text()
ing = app.pipeline.ingest("molder7", text, "document", source_path="data/inputs/sample_molder_report.md")
print(f"created {len(ing.created)} records, rejected {ing.rejected}")
for r in app.store.get_case_records("molder7"):
    if r.item_type in ("turning_point", "cue"):
        print(render_record(0, r))

section("6. case linker on press4")
lrun = app.linker.run(case)
print(f"similar cases: {lrun.similar_cases} skipped={lrun.skipped} failed={lrun.failed}")
if lrun.result:
    for rel_id in lrun.result.relation_ids:
        rel = [x for x in app.store.get_relations() if x.relation_id == rel_id][0]
        print(f"+ {rel.source_record_id} {rel.type.value} {rel.target_id}: {rel.note}")
    for rej in lrun.result.rejected:
        print(f"- rejected ({rej.reason}): {rej.proposal}")

section("cost of this run")
print(format_cost_report(cost_report(app.store.conn, app.models, after_call_id=start)))
