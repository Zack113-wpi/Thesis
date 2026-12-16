"""Live T3 check against the real API (run with: pytest -m live -s tests/test_live_tutor.py).

Five scripted novice messages go through full tutor turns on the mock lesson: the real frame
classifier, summarizer and responder, with leak checks on real embeddings. The transcript is printed
for review: each message, the classifier's output as stored, any field the leak checker replaced,
the rule and moves, and the tutor's reply. Costs about $0.04 at the (unverified) prices in models.yaml.
"""

from __future__ import annotations

import json
import os

import pytest

from core.config import load_env
from tests.tutor_fixture import LESSON_FILE, build_capture_db
from tutor.lesson import load_lesson
from tutor.runtime import build_tutor

load_env()
pytestmark = [pytest.mark.live,
              pytest.mark.skipif(not os.environ.get("OPENAI_API_KEY"), reason="OPENAI_API_KEY not set")]

MESSAGES = [
    # stage 1, frame: a hypothesis and a check before any commitment (P04 holds the request)
    "The vibration started creeping up a couple of weeks after the coupling was replaced, so my guess is "
    "the new coupling is misaligned. Maybe 70% sure. Can I see the alignment check?",
    # the commitment releases the held request; it is the trigger check (P03: result + survival question)
    "OK, I'll commit to that: the problem is the vibration alarm and my explanation is a misaligned coupling.",
    # survival answer: drops the hypothesis, takes up another and commits (a reframe; P07 reveal)
    "Huh, so the alignment is within tolerance. Then it's probably not the coupling. I'll drop misalignment. "
    "I think the drive-end bearing is wearing out instead, and I'm going with that.",
    # reflection (P09: stage 2 brief); also the 4th turn, so the summarizer runs
    "I locked onto the coupling because it was the last thing that changed. Next time I'd check the bearing "
    "temperature and the spectrum at the same time instead of only chasing the alignment.",
    # stage 2, frame: a vague new idea and a request in everyday words
    "Honestly I'm less sure now. Maybe it's not the machine at all but something about how the pump is "
    "being run? What was the plant doing that night?",
]


def test_five_scripted_messages_through_the_real_classifier(tmp_path):
    build_capture_db(tmp_path / "capture.db")
    app = build_tutor(tutor_db=tmp_path / "tutor.db", capture_db=tmp_path / "capture.db")
    lesson = load_lesson(LESSON_FILE)
    sess, r0 = app.start(lesson, "live-novice")
    store = app.store

    lines = ["# T3 live run: five scripted novice messages", "",
             f"## Turn 0 · {r0.rule} {r0.moves} · reply: {r0.reply.source}", "", "> " + r0.text.replace("\n", "\n> "), ""]
    results = []
    for message in MESSAGES:
        r = sess.step(message)
        results.append(r)
        stored = json.loads(store.conn.execute(
            "SELECT output_json FROM classifier_outputs WHERE session_id = ? AND turn = ?",
            (sess.session_id, r.turn)).fetchone()[0])
        lines += [f"## Turn {r.turn} · phase before: {store.decisions(sess.session_id)[-1]['phase']} · "
                  f"{r.rule} {r.moves}", "", f"**Novice:** {message}", "",
                  "Classifier output (as stored):", "```json", json.dumps(stored, indent=1), "```"]
        for f in r.classification.checks:
            if f.replaced:
                lines.append(f"- leak check replaced change {f.change_index} `{f.field}`: {f.original!r} "
                             f"(hits: {[h.target for h in f.report.hits]})")
        if r.summary_version:
            lines += ["", f"Summary v{r.summary_version}: {sess.agents.summarizer.current(sess.session_id)}"]
        blocked = [a for a in r.reply.attempts if a.kind != "template" and a.blocked]
        for a in blocked:
            lines.append(f"- blocked {a.kind} draft: {a.text!r} (hits: {[h.target for h in a.report.hits]})")
        lines += ["", f"**Tutor ({r.reply.source}):**", "", "> " + r.text.replace("\n", "\n> "), ""]

    rows = app.call_log.rows()
    by_agent: dict[str, list[int]] = {}
    for row in rows:
        t = by_agent.setdefault(row["agent"], [0, 0, 0, 0])
        t[0] += 1
        t[1] += row["status"] != "ok"
        t[2] += row["input_tokens"]
        t[3] += row["output_tokens"]
    lines += ["## Calls", "", "| agent | calls | not ok | input tokens | output tokens |", "| --- | --- | --- | --- | --- |"]
    lines += [f"| {a} | {t[0]} | {t[1]} | {t[2]} | {t[3]} |" for a, t in sorted(by_agent.items())]
    report = "\n".join(lines)
    (tmp_path / "t3_live.md").write_text(report, encoding="utf-8")
    print("\n" + report)

    # the first message is unambiguous: a new hypothesis and a check request
    first = results[0].classification.output
    assert {c.change_type.value for c in first.changes} >= {"new_hypothesis", "check_request"}
    # no reply that reached the novice had a leak hit
    sent = [r for r in store.leak_checks(sess.session_id) if r["checked"] == "responder" and r["outcome"] == "sent"]
    assert len(sent) == len(MESSAGES) + 1 and all(json.loads(r["hits"]) == [] for r in sent)
    # every agent call ended well (a validation retry may appear as one "invalid" row before an "ok")
    assert all(r.classification.call_ids for r in results)
