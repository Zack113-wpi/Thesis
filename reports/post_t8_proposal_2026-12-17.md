# After T8: proposed work up to the deadline (2026-12-17)

> **Decided 2026-12-17:** Q50 (a), simulation only, so there is no pilot prep. Q51–Q56: the recommendations, with the code freeze on 2027-02-28.

All 15 milestones in the plan are done: C1–C7 and T1–T8. There are 592 offline tests. The deadline is 2027-05-01, about 19 weeks away.

The spec's goal is "to show the system works and to log enough to analyze it in the thesis". It defines nothing after T8 except one item marked "later". So everything below is a proposal. The working rules stay the same:
- one item at a time;
- tests and a report after each item, then I wait for your go-ahead;
- nothing on your protected list (schemas, record types, relation types, gap rules, policy rules, hint levels) changes without your decision.

**What I need from you:** answers to Q50–Q56 (§3).
- Q50 is about your research design, so I give no recommendation for it.
- Each of the others has a recommendation.

**Cost if you take the recommendations (and Q50 is simulation only):** about $4 in live calls.

## 1. What is still open

**From the spec:**
- **Follow-up questions from the tutor.** "No match returns 'Not recorded in this case' and is logged to `unmatched_requests` (these become follow-up questions for the capture side later)."
  - The end-to-end report lists these requests, grouped, with the closest check.
  - Nothing sends them back to capture yet.

**From earlier decisions:**
- **Q48 (c):** a capture step that proposes links between new records and the turning points' trigger cues. Left for after T8.
- **Q49 (b):** a compiler rule that sends stage-start context from the same answer as a check's observation to that check. Left until another case shows the same problem.

**From the reports:**
- **Unreviewed lessons:** 8 lessons in `data/lessons/` are still `reviewed: false`:
  - T1's mock lesson;
  - T6's `pump_p101`, `pump_p101_ref` and `pump_p101_handbuilt`;
  - T7's four.
- **No resume in `tutor run`:** after `/quit`, a session can't be resumed (T4). This only matters if real people use the tutor.
- **Hint 1 is generic:** level 1 of the hint ladder is the same question in every stage (a T6 smaller choice you can still change).

**Not shown yet:**
- **One field only, end to end.** Capture's early demos (C2, C4) used a moulding report and a press interview. But every lesson, simulated session and end-to-end run so far is about pumps and one fan. Nothing in the code is pump-specific, but no run has shown that.
- **One run each.** Every number in the reports comes from a single run of its settings. Since C6's final settings, the harness has recovered 5 or 6 of 10 hidden items (runs 3–5 and the end-to-end run), but no setting has been run twice.
- **The frame classifier is most of the cost.**
  - It runs once per novice turn on the strong tier: 94 % of the tutor's cost at T5, and $0.85 of the $0.92 in T8's second set.
  - A cheaper tier has never been measured.

**Housekeeping:**
- **No run guide:** there is no README or guide to running the system.
- **Not on `main`:** all the work, 24 commits, is on the branch `claude/kind-galileo-byy7zz`. `main` still has only its first commit.
- **No log export:** the logs can be analysed only in SQLite. There is no export to CSV.

## 2. Proposed work items

| Item | What | Decision | Live cost |
| --- | --- | --- | ---: |
| P1 | Run guide and log export | none | $0 |
| P2 | A review pack for the 8 unreviewed lessons, plus one new reviewer flag | Q55 | $0 |
| P3 | Replay of the frame classifier on the cheap tier | Q52 | ≈ $0.10 |
| P4 | The follow-up loop: the novices' "not recorded" requests become capture questions | Q51 | ≈ $1.10 |
| P5 | A second field, end to end | Q53 | ≈ $1.30 |
| P6 | Repeat runs, so the thesis can report ranges | Q54 | ≈ $1.40 |
| P7 | Thesis support: results across milestones, figures, a system description | Q56 | $0 |
| Pilot prep | Only if Q50 is (b): resume, anonymous learner IDs, a facilitator guide | Q50 | $0 |

**P1. Run guide and log export.**
- **`README.md`:** installing the package, the `.env` key, and the three command-line tools (`capture`, `tutor`, `e2e`). It includes a worked walkthrough (capture a case, compile, review, approve, run a session, read the trace and reports), where the data goes, and what a run costs.
- **`scripts/export_logs.py <db> <folder>`:** writes one CSV per table of a `capture.db` or `tutor.db`, for analysis in Python, R or a spreadsheet.
  - Prompt text and raw outputs in `llm_calls` would be left out unless asked for, to keep the files small.
  - A test checks the CSVs against the database.

**P2. Lesson review pack.**
- **One sheet per unreviewed lesson,** listing what to check before `tutor lesson approve`:
  - what is released at each stage start;
  - each check's name, and whether the name gives the next frame away (T8 §11);
  - the trigger check;
  - the compile flags;
  - the structural checks.
- **Reviewing stays yours.** The pack only makes it quicker.
- **One new flag in compile reports:** context released at a stage start that came from the same answer as one of the stage's check observations. This was the Q49 pattern. It is a flag for you, not a rule; Q49 (b) would be the rule (Q55).

**P3. Classifier replay (Q52).**
- **What it does:** sends the 257 classifier calls logged in T8's two session sets to the cheap tier, with the same inputs.
- **What it compares:** the change types, the frame labels, and the turning-point outcome each set of labels would give.
- **Why it matters:** if the cheap tier agrees closely, a session costs about a fifth as much. That would make more and longer runs affordable, here and in any study with people.
- **What changes:** nothing in `config/models.yaml`, unless you decide afterwards (Q6 put the classifier on the strong tier).

**P4. The follow-up loop (Q51).**
- **What it does:** the spec's "later" item. The novices' "not recorded" requests go back to capture as CDM questions for the expert.
- **The design** under the recommendation is Q51 (a).
- **How it's measured:** on T8's end-to-end case:
  1. one question round made from set 2's 23 requests, answered by the synthetic expert, who answers "doesn't recall" where the full story is silent, as most of the coupling questions will be;
  2. the lesson recompiled, then reviewed by you;
  3. a new set of sessions.
- **The question:** does "not recorded" fall, and do the novices get answers the case didn't have before?

**P5. A second field, end to end (Q53).**
- **The case:** a synthetic case in C6's format, written by me and checked by you before any run:
  - a first-pass account that leaves out cues, an alternative and a turning point;
  - a hidden full story with scripted answers;
  - an answer key.
- **The run:** `e2e run` on it, your review, then 10 sessions.
- **Code changes:** none planned. Anything in the code that turns out to assume pumps would be fixed as a bug, and reported.

**P6. Repeat runs (Q54).**
- **What runs:** two more C6 harness runs with today's settings, and one more set of sessions on the T8 lesson v2.
- **What it gives:** the thesis can give capture recovery and turning-point outcomes as ranges over 3 runs, rather than single numbers.

**P7. Thesis support** (after the code freeze, Q56).
- **Results across milestones:** one report gathering every milestone's measured results, with where each comes from.
- **Figures:** PNGs made from the logs by a script, so they can be remade. For example: turning-point outcomes per persona, hint levels, cost per component, and capture recovery per round.
- **A system description to adapt:** the components, the data flow, the policy rule table and the disclosure rules, drawn from `PLAN.md` and the code.

**Pilot prep** (only if Q50 is (b)):
- `tutor run --resume`;
- learner IDs that carry no names;
- a short guide for whoever sits with the participant;
- the P1 export.

**Merging to `main`:** this needs a pull request, and I make one only when you ask. Say if you want one.

## 3. Questions

**Q50. Will real people use the system before the deadline?** No recommendation; this is your research design. It changes P5 and P6.
- **(a) Simulation only.** The thesis evaluates the system with the synthetic expert and the simulated novices, as T5–T8 did.
- **(b) A small pilot.** One real expert's material (a document and one interview round through `capture`), and a few real novices on `tutor run`.
  - It needs your institution's approval for studies with people. You know that process and how long it takes.
  - I'd add the pilot prep above.
- **(c) Real expert material, simulated novices.** A real account (for example, a published incident or maintenance report, or an expert's write-up with permission) is captured and compiled. The sessions stay simulated.
  - This could replace P5's synthetic case.

**Q51. The follow-up loop (P4).**
- **(a) A new input kind and a ninth gap rule.**
  - The handoff:
    - `tutor requests --tutor-db <db> --lesson <id> --out requests.json` writes the grouped "not recorded" requests, each with the record behind its closest check.
    - `capture requests --case <id> --file requests.json` stores that file through Merge as an input of a new kind, `novice_requests`. No records are written from it.
  - A ninth gap rule, `novice_request`, opens one gap per request group not yet asked, targeted at the closest check's record, so the answer is placed next to it.
  - The question writer phrases the question like any other gap, and the answer comes back through the normal loop (`capture answer`).
  - The JSON file is the only link between the two halves. The tutor still reads capture only through `capture.retrieval`, and capture never reads `tutor.db`.
  - This changes an input kind and a gap rule, both on your protected list.
- **(b) An interview guide only.** The same `tutor requests` file, written as a Markdown interview guide. You ask the expert yourself and feed the answers back with `capture ingest --kind transcript`.
  - No schema change.
  - The loop isn't automatic, so the harness can't measure it as it stands.
- **(c) Leave it.** The end-to-end report's list stays as it is.

**Recommendation:** (a). It closes the loop the spec describes, and the harness can measure it.

**Q52. The frame classifier's tier (P3).**
- **(a) Run the replay now** (≈ $0.10) and decide the tier on its results.
- **(b) Keep the strong tier** without measuring.

**Recommendation:** (a).

**Q53. A second field (P5).**
- **(a) An aerospace maintenance case.** Your thesis field, and far from pumps. A fault traced on the ground, with a first frame that a check rules out and a later reframe. The scenario goes to you before any run.
- **(b) A field outside mechanical systems,** for example electrical power or process control.
- **(c) Skip.** Or replace it with real material, if Q50 is (c).

**Recommendation:** (a), unless Q50 brings real material.

**Q54. Repeat runs (P6).**
- **(a) Two more C6 harness runs** (≈ $0.45) **and one more session set on lesson v2** (≈ $0.95).
- **(b) As (a), plus a second full end-to-end run from scratch** (≈ $1.30 more, and one more lesson for you to review).
- **(c) None.**

**Recommendation:** (a).

**Q55. The two earlier "later" items.**
- **(a) P2's reviewer flag only.** Q48 (c) and Q49 (b) stay unbuilt unless P5's case shows the same problems.
- **(b) Build Q49 (b)'s compiler rule now.** This changes an assignment rule.
- **(c) Build both.** Q48 (c) is a new capture step, measured with a harness run (≈ $0.25).

**Recommendation:** (a). Each problem appeared once, in one case. The flag puts it in front of you at review, which is where Q49 was caught.

**Q56. A code freeze.**
- **(a) 2027-02-28.** After that date, fixes only. March and April go to P7 and the writing.
- **(b) 2027-03-31.**

**Recommendation:** (a). It leaves two months for writing, with the figures and results remade from the logs as needed.

## 4. Order, if you take the recommendations

| When | Items | Live cost |
| --- | --- | ---: |
| Now to early January | P1, P2, P3 | ≈ $0.10 |
| January | P4, then P5 | ≈ $2.40 |
| February | P6; the pilot, if Q50 is (b) | ≈ $1.40 |
| 2027-02-28 | Code freeze (Q56) | |
| March and April | P7; fixes only | $0 |

**Total:** about $4 in live calls, if Q50 is simulation only. If P3 moves the classifier to the cheap tier, the session sets in P4–P6 cost less, about $0.20 each instead of about $0.95.

I'd start with P1 on your word. Each item ends with its tests and a short report, as before.
