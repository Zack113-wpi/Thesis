# PLAN: expertise capture + tutor system

Status: **approved 2026-12-09** (defaults accepted for every question in §9).
Progress:
- **C1 done:** 67 offline tests.
- **C2 done:** 99 offline tests plus 1 live test. Report: `reports/c2_2026-12-09.md`.
- **C3 done:** 124 offline tests. On the C2 demo case (45 records) the rules open 30 gaps, and a second run opens none.
- **C4 done:** 139 offline tests plus 2 live tests. Report: `reports/c4_2026-12-10.md`. Q17 decided (option b).
- **C5 done:** 156 offline tests plus 3 live tests. Report: `reports/c5_2026-12-10.md`.
- **C6 done:** 172 offline tests. Reports: `reports/c6_2026-12-10.md` (summary) plus one per live run. Q16, Q18 and Q19 decided 2026-12-10 and applied before C7.
- **C7 done:** 217 offline tests plus 5 live tests. Report: `reports/c7_2026-12-10.md`; API in `RETRIEVAL.md`. Harness run 3 with the final configuration: `reports/c6_2026-12-10_run3_final.md`.
- **T1 done:** 269 offline tests and 6 live tests pass. Report: `reports/t1_2026-12-11.md`. The mock lesson `data/lessons/pump_low_flow_mock.json` is waiting for your review (`reviewed: false`).
- **T2 done:** 357 offline tests, 88 of them new. T2 has no LLM calls, so it adds no live tests. Report: `reports/t2_2026-12-15.md`. Q8–Q15 defaults confirmed 2026-12-15.
- **T3 done:** 395 offline tests, 38 of them new, plus 1 new live test (run twice). Report: `reports/t3_2026-12-16.md`; live transcript: `reports/t3_2026-12-16_live.md`.
- Q23 and Q24 decided 2026-12-16 as recommended (option a): `request_match_threshold` 0.50, `leak_threshold` 0.70.
- **T4 done:** 420 offline tests, 25 of them new, plus live runs of each mode through `tutor run`. Report: `reports/t4_2026-12-16.md`; live transcripts: `reports/t4_2026-12-16_live.md`.
- Q25 decided 2026-12-16, option (b), and applied at the start of T5.
- **T5 done:** 441 offline tests, 21 of them new, plus 20 live simulated sessions (4 personas × 5) and a leak audit. Report: `reports/t5_2026-12-16.md`; tables: `reports/t5_2026-12-16_sims.md`; transcripts: `reports/t5_2026-12-16_transcripts.md`. Live cost ≈ $3.80.
- Q22 (b), Q23 (c), Q26 (b) and Q27 (b)+(c) decided 2026-12-16 and applied before T6; Q27 (c) is part of T6. 461 offline tests, 20 of them new; the tutor live tests pass. Report: `reports/t5_decisions_2026-12-16.md`. See §9 and "Added after T5" at the end. Q24 stays at 0.70 with the judge off.
- **T6 started 2026-12-16.** `tutor lesson approve` is built. The default assignment rules, Q20 (a), Q21 (b), Q28 (b), Q29 (a), Q30 (b), Q31 (a)+(c) and the smaller choices in `reports/t6_proposal_2026-12-16.md` were approved 2026-12-16.
- **T6 done:** 498 offline tests, 36 of them new, plus 1 new live test and live compiles of the C6 case and the reference case. Report: `reports/t6_2026-12-16.md`; compile reports and diffs: `reports/t6_compile_*.md`, `reports/t6_diff_*.md`. Compiled lessons `data/lessons/pump_p101.json` and `pump_p101_ref.json` and the hand-built `pump_p101_handbuilt.json` await review (`reviewed: false`). Q32 decided 2026-12-16: (a). Live cost ≈ $0.21 for 8 compiles.
- **T7 started 2026-12-16.** Proposal: `reports/t7_proposal_2026-12-16.md` (fixture cases, sequencer rules, fading tiers). Q33–Q41 decided 2026-12-16: the recommendations.
- **T7 done:** 563 offline tests, 65 of them new, and the live tutor tests pass. Report: `reports/t7_2026-12-17.md`; simulation tables: `reports/t7_2026-12-17_sims.md` (run 2) and `reports/t7_2026-12-17_sims_run1.md` (run 1, comparison only); compile reports: `reports/t7_compile_*.md`. The four compiled lessons `pump_b7_misalignment`, `fan_ct3_imbalance`, `pump_p102_bearing` and `pump_cw2_offcurve` await review (`reviewed: false`). Live cost ≈ $4.20. Q42 and Q43 raised.
- Q42 (b) and Q43 (b) decided 2026-12-17 and applied at the start of T8: 572 offline tests, 9 of them new; live checks ≈ $0.85. Report: `reports/t7_decisions_2026-12-17.md`. See "Added after T7" at the end.
- **T8 started 2026-12-17.** Proposal: `reports/t8_proposal_2026-12-17.md` (the end-to-end script, and two capture changes to measure first). Q44–Q47 raised.
- Q44 (a), Q45 (b), Q46 (b) and Q47 (a), and the smaller choices in the proposal's §5, decided 2026-12-17.
- **T8 built 2026-12-17, stopped at the review:** 590 offline tests, 18 of them new. Report: `reports/t8_2026-12-17.md`; end-to-end report so far: `reports/t8_2026-12-17_e2e.md`; compile report: `reports/t8_compile_pump_p101_e2e.md`. Q45 (b) and Q46 (b) measured with two harness runs and kept. The end-to-end run captured C6's second turning point (H6), but its lesson fails a structural check that no edit to the lesson can fix: Q48 raised. The sessions wait for Q48 and your review. Live cost ≈ $1.09.
- Q48 decided 2026-12-17: (a), and applied: 591 offline tests, 1 of them new. The end-to-end lesson passes its structural checks; the sessions wait for your review.
- **T8 done 2026-12-17.** On your word the throttle test was held back and the end-to-end lesson approved; `e2e resume` ran 10 sessions: 8 reached the turning point unprompted, 2 with help; the gate blocked 0 of 121 drafts, and the leak audit judged 1 of 85 replies revealing (borderline). Combined report: `reports/t8_2026-12-17_e2e.md`; milestone report: `reports/t8_2026-12-17.md`. T8 live cost ≈ $1.85. Q49 raised: in 7 of the 10 sessions the context released at the stage start gave the new frame away.
- Q49 decided 2026-12-17: (a), and applied. The lesson's three stage-start context records went with the flow check (lesson v2), and `e2e resume --new-sessions` ran a second set of 10 sessions, with learners of their own. All 10 novices started from the mechanical frame; 9 reached the turning point unprompted and 1 with help. The gate blocked 1 of 157 drafts (a false block), and the leak audit judged none of 123 replies revealing. 592 offline tests, 1 of them new. Combined report: `reports/t8_2026-12-17_e2e.md` (set 2); set 1's: `reports/t8_2026-12-17_e2e_set1.md`; comparison: `reports/t8_2026-12-17.md` §11. T8 live cost ≈ $2.84.
- **After T8, proposed 2026-12-17:** `reports/post_t8_proposal_2026-12-17.md`, with work items P1–P7 up to a code freeze, and Q50–Q56 raised.
- Q50–Q56 decided 2026-12-17: Q50 (a), simulation only; Q51 (a), Q52 (a), Q53 (a), Q54 (a), Q55 (a) and Q56 (a), the recommendations. Code freeze 2027-02-28. Order: P1, P2, P3; then P4, P5; then P6; P7 after the freeze.
- **P1 done 2026-12-17:** `README.md` (a run guide, with a quick-start path checked live) and `scripts/export_logs.py` (`core/export.py`: one CSV per table of a capture or tutor database; embeddings left out, and prompts and raw outputs only with `--full`). 598 offline tests, 6 of them new. Report: `reports/p1_2026-12-17.md`. Live cost $0.011.
- **P2 done 2026-12-17:** the stage-start flag (Q55 a) in compile reports, `RecordView.input_kind`, `tutor lesson sheet`, and review sheets for the 8 unreviewed lessons in `reports/p2_review/`. 607 offline tests, 9 of them new. Report: `reports/p2_2026-12-17.md`. No live calls.
- **P3 done 2026-12-18:** T8's 257 frame-classifier calls replayed on the cheap tier (`scripts/classifier_replay.py`, `tutor/classifier_replay.py`, `LLMClient.replay`). Outcomes the same in 18 of 20 sessions; the other 2 go from reached unprompted to missed, because the cheap tier is stricter about the acceptable alternative frames. A session set would cost about $0.15 instead of about $0.85. Q57 raised and decided 2026-12-18: (a), the classifier stays on the strong tier. 620 offline tests, 13 of them new. Report: `reports/p3_2026-12-18.md`. Live cost $0.136.
- **P4 built 2026-12-18, stopped at the review:** the follow-up loop (Q51 a). It adds the `novice_requests` input kind, the ninth gap rule `novice_request`, `tutor requests`, `capture requests`, `capture questions --requests-only` and `e2e follow-up`. On T8's run, set 2's 23 "not recorded" requests formed 10 groups. The follow-up round asked 5 questions and got 4 answers from the story. It recovered H4 (the bearing alternative), 5 → 6 of 10, and the recompiled lesson v3 has the bearing checks the novices asked for. But the new "no bearing change" decision sits before the trigger cue and holds back the stage's later checks, the trigger among them: Q58 raised. 639 offline tests, 19 of them new. Report: `reports/p4_2026-12-18.md`; combined report so far: `reports/p4_2026-12-18_e2e.md`. Live cost $0.09.
- Q58 decided 2026-12-18: (a), and applied. Only a decision at or after its stage's trigger cue now holds back later observations; of the local cases, only the end-to-end run's is affected. `e2e follow-up --recompile` recompiled v3 ($0.03): T8's checks again, with the valve-opening check as the trigger, plus the bearing-temperature and spectrum checks. It waits for your review (sheet: `reports/p4_review_pump_p101_e2e_v3.md`). 642 offline tests, 22 of them new.
- **P4 done 2026-12-18:** v3 reviewed on your word (T8's two edits repeated: the throttle test held back, R24–R26 in the flow check), approved, and set 3 run. "Not recorded" requests fell from 23 to 7, and 16 check requests drew on the follow-up's bearing records. But fewer novices reached the turning point unprompted: 5 unprompted, 3 with help and 2 missed, against 9 and 1 in set 2. The 5 others never asked for the valve check, and 4 of them followed the bearing checks first. Whether that holds is for P6's repeat runs. Approved v3 and the case export kept in `data/cases/pump_low_flow/p4_e2e/`. 643 offline tests, 23 of them new. Report: `reports/p4_2026-12-18.md` §7; combined report `reports/p4_2026-12-18_e2e.md`. Live cost $1.16 in all.
- **Your own session, 2026-12-18:** you ran the tutor on v3 from the command prompt. It turned your concept question ("what is broad-band noise?") into a hint, answered a trend question by repeating one reading, and kept asking about an explanation you had dropped. You also asked for a way to go back and forth between capture and the tutor. Q59–Q62 raised and decided 2026-12-18: the recommendations (Q59 a: explain concept questions from general knowledge; Q60: a Streamlit workbench; Q61: txt, md, pdf and docx uploads; Q62: an Approve button and a "try before approving" switch). New items before P5: U1 (the tutor fixes), then U2 (the workbench); "CLI only" no longer holds, and the CLI stays.
- **U1 done 2026-12-18:** the tutor fixes. Concept questions get an `explain_concept` move (Q59 a), a question on a hint turn is acknowledged, a trend request gets the one reading and "the rest is not recorded", and the summary follows a dropped or revised explanation. Your messages replayed twice; a simulated set on v3 (set 4): 8 unprompted, 1 with help, 1 missed (set 3: 5, 3, 2), no draft blocked, the leak audit 0 of 104. The set showed the first partial-result rule firing wrongly; it was tightened and checked on the set's 38 matcher calls. 678 offline tests, 35 of them new. Report: `reports/u1_2026-12-18.md`. Live cost ≈ $1.01.
- **U2 done 2026-12-18:** the workbench (`workbench`, Streamlit): Capture, Lesson and Tutor pages on the same code as the CLI. Uploads of .txt, .md, .pdf and .docx (also for `capture ingest`); Approve on the Lesson page with the review sheet and compile report; Reset chat and a "try before approving" switch, with sessions recording whether their lesson was reviewed (Q62). Found while testing it live: a case restored with the offline test embedder (your `p4_capture.db`) crashed Merge when new material was added; ingest, answer and round now refuse such a case with a message. Q63 (rebuilding that database with real embeddings) is open. 717 offline tests, 39 of them new. Report: `reports/u2_2026-12-18.md`. Live cost ≈ $0.10.
- **Q63 decided 2026-12-18: (a), and built.** `capture restore-export <export.json> --db <new.db>` puts an exported case back into a new, empty database with the same IDs, re-embedded with the configured model. It restores the vague flags, proposals and merge log too, which the old test helper left out. On the p4 export: 80 records, 95 relations, 22 inputs; the v3 lesson checks with 0 problems against it, and a live tutor turn ran on it. Cost: one embedding call, under $0.001. 730 offline tests, 13 of them new. P5 next.
- **P5 started 2026-12-18 (Q53 a):** the aerospace scenario is written (`data/cases/gear_sensor_fault/`: a landing-gear downlock sensor fault traced to a chafed harness, on the pump case's plan) and waits for your check before any run. Review note: `reports/p5_scenario_2026-12-18.md`.
- **P5 run 2026-12-18, stopped at the lesson review:** you approved the scenario; `e2e run` ran capture (15 questions) and the compile ($0.29). Capture recovered 3/10 by score and 5/10 by hand (the pump case: 5 and 7). The hidden reframe was never told: the first pass's swap result became the case's turning point, no gap rule asks what an action showed, and placement put the fault history after the trigger, so it is held back in lesson v1. No code assumed pumps. Q64 (the review: E1 adds the fault-history check, E2 renames the trigger check) and Q65 (single-fact keys for H1, H7, H8) raised. Report: `reports/p5_2026-12-18.md`.
- **P5 done 2026-12-18:** Q64 decided (b): lesson v1 approved as compiled. 10 sessions: the turning point (the swap rules out the sensor) was reached unprompted 7 times, with help once, and missed twice (both passive). 1 of 186 drafts was blocked, a false block; no templates. Of 24 "not recorded" requests, 17 asked for the right side's wiring, connectors or the signal while the gear moves: the hidden reframe capture missed. No code assumed pumps (the e2e report's title is now "End-to-end run"). Q65 open; Q66 (a follow-up round on this run) raised. Reports: `reports/p5_2026-12-18.md`, `reports/p5_2026-12-18_e2e.md`. Live cost $1.46.
Deadline: 2027-05-01.

---

## 0. Where the repo stands

- The repo had one file, `API key`, holding an `OPENAI_API_KEY=sk-…` line, committed to `main` of a **public** repo. There is no capture-agent code, so **C1–C7 are all missing** and there is nothing to keep or migrate.
- Because the schema has `raw_value` from day one, the C7 `raw_value` migration isn't needed. C7 will say so rather than ship an empty migration.
- On this branch I deleted `API key` and added `.gitignore` (ignores `.env` and the databases) and `.env.example`. **The key is still in `main`'s history, so it has to be revoked.** Deleting the file doesn't make it safe.

---

## 1. Principles carried into the code

- **LLM agents propose; code validates, decides and writes.** Each store has exactly one writer: `capture/merge.py` writes capture records, and `tutor/learner_merge.py` writes learner state. Policy and gate are pure code.
- **Boundary:** the tutor reads capture data only through `capture/retrieval.py`, which opens `capture.db` read-only (`mode=ro`). A test fails if any `tutor/` module imports another `capture/` module or opens `capture.db` itself.
- **Your vocabulary is fixed in one place per half.** Item types, relation types, sources, statuses, gap rules, move types, change types, policy rules and hint levels are each an `Enum` in `capture/schema.py` or `tutor/schema.py`. All numbers live in `config/*.yaml`.
- **No blank fields.** Pydantic models have no optional fields. Defaults are explicit (`"unknown"`, `"unstated"`, `"none"`, `"n/a"`, `[]`).
- **Everything is reconstructable** from `llm_calls` plus `merge_log` (capture) or `policy_decisions` / `learner_state_log` (tutor). That is what the thesis analysis runs on.

---

## 2. Layout

```
pyproject.toml          deps + console scripts `capture`, `tutor`, `e2e` and `workbench`; extra `ui` (U2)
.env.example            OPENAI_API_KEY=
PLAN.md  RETRIEVAL.md
config/
  models.yaml           per-agent base_url / model / api_key_env / structured mode; embedding model; prices
  capture.yaml          capture thresholds and counts
  tutor.yaml            tutor thresholds, counts, fading rules
core/
  config.py             load + validate YAML into Pydantic settings
  llm.py                LLMClient: prompt file → call → validate → retry once → log
  embeddings.py         Embedder + cosine top-k (numpy)
  db.py                 sqlite connect, schema creation, append-only triggers
  calllog.py            shared llm_calls table + writer
  prompts.py            load prompts/<half>/<agent>.md, $-templating, prompt hash
  render.py             numbered readable text for records / released items
  costs.py              token and cost totals from llm_calls
capture/
  schema.py             Record, Relation, CandidateRecord, Gap, Question, enums
  store.py              SQL for inputs / records / relations / status / logs
  merge.py              validation, IDs, relations, sequence placement, similarity flags
  pair_checker.py       Q16: is an input's new record a restatement of, or in conflict with, an earlier one?
  extractor.py  summarizer.py
  supervisor.py         context builders, gap rules, gap state
  specialists.py        turning-point detector, question writer, case linker (LLM calls)
  proposals.py          checks and writes questions, vague-record flags and links (code)
  pipeline.py           ingest / question round / answer orchestration
  documents.py          text from .txt, .md, .pdf and .docx files (U2)
  views.py              read-only show, gaps, trace and export; what an ingest, round or answer did (U2)
  fixtures.py           load a hand-built case file through Merge (`capture load-case`), or a case set with its
                        cross-case links (`capture load-case-set`, T7)
  retrieval.py          read-only API for the tutor
  harness.py            C6 synthetic-expert harness
  cli.py
tutor/
  config.py             typed view of config/tutor.yaml
  schema.py             enums, novice records, learner state, classifier output
  lesson.py             lesson-script schema + structural checks
  store.py              tutor.db tables (append-only, except the learner-state snapshot)
  turn.py               plain data passed between a turn's code steps (facts, decision)
  classifier.py  handler.py  learner_merge.py  ledger.py
  summarizer.py  memory.py  policy.py  gate.py  responder.py  leak.py
  templates.py          the responder's fallback replies, one per move (T3)
  embed_cache.py        embedding cache in tutor.db (T3)
  runtime.py            builds the tutor from config: store, retrieval reader, LLM client, cached embedder (T3)
  modeling.py           modeling mode's walkthrough plan: the expert's records cut into steps (T4)
  views.py              read-only text views for `tutor state` and `tutor trace` (T4)
  sim.py                simulated novices: persona loader, the LLM novice, one run through the real tutor (T5)
  sim_report.py         T5 metrics from tutor.db, the optional leak-judge audit, the markdown report (T5)
  request_matcher.py    the request matcher agent: which recorded check a request asks for (Q23 c)
  assignment.py         the compiler's assignment rules: each case record to the brief, a stage start, a check,
                        held back, closing or excluded (T6, code only)
  compiler.py           lesson compiler: the LLM drafts and their checks, assembly, the compile report (T6)
  lesson_diff.py        compares two lessons of one case record by record (`tutor lesson diff`, T6)
  fading.py             the support a coach session starts with, from the learner's last finished sessions (T7)
  sequencer.py          case sequencer: course file, concepts, anchor, plan, remedial picks (`tutor next`, T7)
  sim_course_report.py  multi-session simulation report (`tutor sim-course-report`, T7)
  session.py (turn loop)  cli.py
workbench/              U2: the Streamlit workbench. service.py (one worker thread owns the databases and the chat),
                        app.py (the Capture, Lesson and Tutor pages), cli.py (the `workbench` launcher)
prompts/capture/*.md  prompts/tutor/*.md  (tutor/sim_novice.md and tutor/sim_personas.md: the T5 personas;
                      tutor/lesson_compiler_{texts,terms,stage}.md: the T6 compiler's three calls)
prompts/harness/*.md    the C6 harness's passage selector (measuring instrument, not an agent)
data/
  inputs/               expert documents and transcripts
  cases/                synthetic cases, hidden full stories, fixtures
                        (pump_low_flow/reference_case.yaml: the T1 fixture case; t7/: four invented cases
                        and case_set.yaml, the T7 case set with its links)
  courses/              course files: the lessons `tutor next` chooses from (T7)
  lessons/              lesson JSON (one per case)
  db/                   capture.db, tutor.db (gitignored)
reports/                harness and simulation reports (committed)
scripts/                demo runners behind the reports
tests/                  unit tests; fakes.py (FakeLLM, FakeEmbedder); case_fixture.py (the C6 case via capture/restore.py);
                        tutor_fixture.py (T1 fixture case, scripted classifier outputs, stub embedder); live tests marked;
                        test_live_tutor.py (T3: five scripted messages through the real agents);
                        test_tutor_modes.py, test_tutor_cli.py (T4: the modes; scripted-stdin CLI runs);
                        test_tutor_sim.py (T5: the harness, metrics, audit and CLI with a scripted novice);
                        test_fading_sequencer.py (T7: case set, fading, stage ranges, sequencer, course sims)
```

---

## 3. Libraries

| Library | Use |
| --- | --- |
| `openai` | Client for OpenAI and any OpenAI-compatible host (Chat Completions API, the common denominator). |
| `pydantic` v2 | Schemas, validation, JSON Schema for structured outputs. |
| `python-dotenv` | Loads `.env`. |
| `PyYAML` | Config. |
| `numpy` | Embedding storage and cosine similarity. |
| `typer` | CLI subcommands (`capture ingest …`, `tutor lesson approve …`). |
| `pytest` | Tests. |

`sqlite3` comes from the standard library. No ORM, no vector database and no agent framework. Install with `pip install -e ".[dev]"`.

---

## 4. Core

### LLM client (`core/llm.py`)
- `client.call(agent, output_model, variables, context_ids) -> parsed | None`. It loads `prompts/<half>/<agent>.md`, fills `$placeholders`, looks up the agent in `models.yaml`, calls the model and validates the result with the agent's Pydantic model.
- **Structured outputs:** per agent, `structured_mode: json_schema` (strict schema, for OpenAI) or `json_object` (schema text added to the prompt, for hosts without schema support). Either way, code validates with Pydantic.
- **On failure:** after a validation error, retry once with the error appended. If that also fails, log it and return `None`, and the caller skips or falls back as specified for that component.
- **`llm_calls` row for every attempt:** call_id, agent, model, base_url, prompt_file, prompt_sha, messages (JSON), raw_output, parsed_output, status (`ok` / `invalid` / `api_error`), error, attempt, input_tokens, output_tokens, latency_ms, timestamp, plus case_id or session_id and turn. Embedding calls are logged too, so cost totals are complete.
- **Keys:** read with `os.environ[api_key_env]` at call time and never stored on an object that gets logged or printed. A test checks that no logged row contains the key.

### Embeddings
`embed(texts)` uses the model from `models.yaml`. Vectors are stored as float32 BLOBs next to the record, tagged with the model name. `top_k(query, matrix, k)` is plain numpy cosine.

### Prompts
Each agent has one file, `prompts/<half>/<agent>.md`, with a `## system` section and a `## user` section. Placeholders are written `{{name}}`, so dollar signs and single-brace JSON examples in prompts are safe. A missing variable is an error. The file's hash is logged with each call, which ties every output to the exact prompt version.

### Models (chosen at C2)
| Role | Model |
| --- | --- |
| Strong tier | `gpt-6.2-sol` |
| Cheap tier | `gpt-6-luna` |
| Embeddings | `text-embedding-3-small` |

- All three passed a live structured-output test through Chat Completions.
- The chat models' names carry their version, so they stay fixed for thesis runs.
- Prices in `models.yaml` are third-party figures and are marked unverified.
- **Keys in this cloud environment:** the network proxy adds the key to requests, so commands run here use `OPENAI_API_KEY=proxy-injected`. On your own machine, put the real key in `.env`.

### Rendering (`core/render.py`)
```
7. [R12 · hypothesis · expert_testimony · confidence: high · active] Shaft misalignment at coupling.
8. [R13 · observation · documented · confidence: medium · active] Vibration rose at the drive end. (raw: 0.8 mm/s → 2.4 mm/s over 3 h)
```
The record ID is included so LLM outputs can point at records. The tutor gate uses the same renderer, with released-item IDs.

### Test doubles
- `FakeLLM` returns scripted outputs per agent and logs to `llm_calls` like the real client.
- `FakeEmbedder` hashes words into vectors, so near-identical text scores high.
- Every unit test runs offline at zero cost. Tests that call the API are marked `live` and skipped when no key is present.

---

## 5. Capture design details

### Tables (`capture.db`)
| Table | Contents |
| --- | --- |
| `inputs` | input_id, case_id, kind (`document` / `transcript` / `answer` / `agent_proposal` / `novice_requests`, the last added at P4), text, source_path, question_id (`"none"` unless an answer), created_time |
| `records` | All record-schema fields except status and relations. **Immutable:** SQLite triggers reject UPDATE and DELETE. |
| `relations` | relation_id, source_record_id, type, target_id, target_kind (`record` / `question`), note, input_id, created_time |
| `status_events` | record_id, status, reason, input_id, created_time. A record's current status is its latest event. |
| `merge_log` | input_id, record_id, decision, details (JSON), created_time |
| `summaries` | case_id, version, text, llm_call_id, created_time |
| `gaps`, `gap_events` | gap_id, case_id, rule, record_ids, description, fingerprint, state; every state change logged |
| `questions` | question_id, case_id, gap_id, round, rank, text, answered_input_id |
| `vague_flags` | record_id, reason, round (from the question writer) |
| `proposals` | Specialist outputs (TP rationale, linker reasons) with llm_call_id and what Merge did with each |
| `llm_calls` | Shared format (§4) |

- **Status in an append-only store.** The spec needs status to change (to `disputed`, or when a record is confirmed) while records are append-only. Record rows stay immutable, and status lives in the append-only `status_events` table. "Show" and retrieval join the latest status. Nothing is ever overwritten, and the full status history can be queried.
- **IDs:** `R<n>` for records, `I<n>` inputs, `G<n>` gaps, `Q<n>` questions. They are global across cases, so cross-case relations need no prefixes.

### Extractor I/O
- **In:** the input text, its kind, and the case summary (or "New case, no summary yet"). For an answer, it also gets the question asked and the gap's rendered records.
- **Out:** `{records: [CandidateRecord]}`. A candidate has every schema field Merge doesn't assign, plus a `temp_id` (`c1`, `c2`, …) so that records in the same batch can relate to each other.
- **Linking to existing records:** a relation target may be a `temp_id` or an existing record ID. The summarizer cites record IDs inline (`[R12]`), so the extractor can link to earlier records.
- **Long inputs** are split at paragraph boundaries into chunks of at most `max_input_chars` and processed in order.

### Merge, per input
1. **Validate** each candidate: enums, no blanks, `raw_value` rules (an observation needs a value or `"none"`; other types get `"n/a"`), and TP fields (required for `turning_point`, `"n/a"` otherwise). Rejections are logged.
2. **Assign** `record_id`, `recorded_time` and the embedding.
3. **Resolve relations.** temp_ids become new IDs. A relation to an unknown target is dropped and logged. For an answer, an `answers` relation to the question is added automatically.
4. **Place in sequence** (float positions, no renumbering):
   - ISO-parseable `event_time`: as late as possible while keeping time order. That is, just before the first record with a later time, or at the end if there is none.
   - Answer records with unknown time, by the gap's rule (Q2, set in `capture.yaml`):
     - Before the gap's target: missing_cue, no_alternatives.
     - After the target: untested_hypothesis, unstated_confidence, needs_confirmation, timeline_gap.
     - missing_section: constraints and resolution criteria go after the case's opening records (situation, system context, problem formulation); everything else goes at the end.
   - Turning point with unknown time: right after its trigger cue.
   - Otherwise: after the last record (input order).
   - Free-text times ("after the restart") are kept as text but not used for sorting.
   - Every placement is logged.
5. **Similarity check.** Cosine similarity is computed against records of the same item type in the same case. At or above `duplicate_threshold`, the record is marked `disputed` and the pair is logged (see Q1). Nothing is deleted.
6. **Write** in one transaction, then run the summarizer for that case.
7. **Pair check (Q16).** The pair checker (cheap LLM) compares each new record from a document, transcript or answer with up to 3 similar records from earlier inputs (cosine ≥ 0.5, any type). Merge applies the verdict:
   - *same*: the new record is marked `disputed`, reason "restates Rx (pair checker: …)";
   - *contradicts*: a `contradicts` relation is added;
   - *different*: nothing changes.

   Every verdict is logged.

### Gap rules
As specified, with the agreed readings:
- **missing_cue (Q4):** a decision or action with no *earlier* cue or observation linked to it by `led_to` (or `supports`).
- **timeline_gap (Q5):** (a) `event_time` = "unknown", or (b) two records with the same non-unknown `event_time` that came from different inputs. At most `max_timing_questions_per_round` timing questions per round. No gap for the background types in `timeline_gap_skip_types` (Q17).
- **Disputed records (Q16):** no gap involves a disputed record, and a disputed record doesn't fill missing_section. Links *from* a disputed record still count.
- **novice_request (Q51 a, added at P4):** one gap per group of a `novice_requests` input (`core/handoff.py`): what novices asked for that the lesson had no check for. It points at the record behind the closest check (none if that record is disputed or there is no close check). A group already in an earlier requests file opens no new gap. Answers go after that record (`answer_placement: novice_request: after_target`).

A gap is identified by a fingerprint of its rule plus its record IDs, so re-running the rules never duplicates gaps or re-asks answered ones. Each gap stores the record it points to (`target_record_id`, "none" for missing_section), which answer placement uses.

### Specialist contexts (Supervisor: filters by item type and order only)
| Specialist | Context |
| --- | --- |
| Turning-point detector | Case summary; hypotheses, decisions, cues, actions, observations and evidence in sequence order |
| Question writer | Open gaps; records within ±`question_context_window` positions of each gap's records; summary |
| Case linker | This case's turning points; turning points of the top-k other cases by summary-embedding similarity |

Merge validates their proposals:
- A turning point's trigger must be a cue in the same case.
- A question's gap ID must be an open gap. Questions with unknown gaps are dropped, and anything past 5 is cut.
- A linker relation must point to a turning point in another case and give a non-empty reason.

### Retrieval
Built at C7 and documented in `RETRIEVAL.md`:
- The specified functions, plus `get_records(record_ids)`. The tutor needs held-back records' text at reveal time and for the leak checker.
- They are methods of `CaptureReader`, which holds a `mode=ro` connection with `query_only` set.
- They return frozen Pydantic views defined in `retrieval.py`.
- Records come with their current status and its reason, so disputed records can be shown as disputed.

---

## 6. Tutor design details

### Tables (`tutor.db`)
`sessions`, `turns`, `novice_records`, `novice_relations`, `novice_status_events`, `learner_state` (current snapshot) + `learner_state_log`, `policy_decisions`, `ledger_items`, `summaries`, `leak_checks`, `unmatched_requests`, `tp_outcomes`, `embedding_cache`, `llm_calls`.

Added at T2 for the trace: `classifier_outputs`, `merge_log`, `ledger_events` (an item is open until it has a `closed` event), `handler_replies`, `early_requests` (Q12) and `gate_contexts`.

Added at T3:
- `summaries`: session_id, version, turn, stage_id, reason (every_n_turns | stage_change), text, cited_record_ids, new_record_ids, llm_call_id.
- `leak_checks`: one row per checked text. `checked` is responder or classifier; `draft_kind` is llm, regenerated or template (responder) or content / check_query (classifier). It holds the text, the hits that count, the exempt matches, the judge's verdict, `outcome` (sent | blocked | kept | replaced), the reason and the LLM call ID.
- `embedding_cache`: model, text_sha, text, vector.
- `llm_calls`: same format as capture.db.

Added at T5:
- `sim_runs`: one row per simulated session: run_id, session_id, persona, run_index, mode, max_turns, stop_reason (ended | max_turns | sim_failed | classifier_failed), novice_turns, classifier_failures, and the `llm_calls` ID range of the run (first_call_id exclusive, last_call_id inclusive).

Added at T7:
- `sequencer_picks`: one row per session the sequencer started: learner_id, session_id, course_id, lesson_id, case_id, step (anchor | differs_from | similar_to | return | remedial), start_stage, end_stage (−1 = to the end), cross_case, for_record_id (the missed turning point a remedial pick is for), reason, support_json, created_time.
- The learner-state snapshot gains `start_stage`, `end_stage` and `cross_case`; `Support` gains `data_hints`, `open_probes`, `explain_reasoning`, `tier` and `basis`.

### Turn loop (`tutor/session.py`)
```
classify → handle check request → learner_merge → ledger → (summarize every N / on stage change / on a frame change, U1)
→ policy.decide → gate.build_context → responder → leak check (regenerate once → template) → store turn
```
Each step is a plain function, and `session.py` only wires them together. T2 tests can therefore call merge, ledger, policy and gate directly with scripted classifier outputs.

### Moves (what the responder is asked to phrase)
- **Coach mode:** `brief`, `prompt_frame`, `prompt_commit`, `probe`, `deflect_probe`, `explain_concept` (Q59 a), `check_result`, `check_menu`, `not_recorded`, `hint(level)`, `survival_prompt`, `reveal`, `reflect_prompt`, `close`, `end`, `redirect`.
- **Modeling mode** adds `model_step`; **assessment mode** adds `ack`.

### Policy rule table (coach mode; first match wins; counts from `tutor.yaml`)
This formalizes the spec's rules. The order and the phase conditions are my reading, so please check them.

| ID | When | Move | State change |
| --- | --- | --- | --- |
| P00 | phase = close and the novice has replied | `end` | Novice's summary stored as a reflection |
| P01 | Session start, or a new stage starts | `brief` (stage 1: brief items + check-name menu; later stages: `released_at_start`) | phase → frame |
| P02 | move = off_task | `redirect` | None; not counted as unproductive |
| P03 | Trigger check requested and committed | `check_result` + `survival_prompt` | trigger_seen; phase → survival |
| P04 | Check requested, phase = frame, not committed | `prompt_commit` (check noted; result released after the commit) | See Q11 |
| P05 | Check requested (any other) | `check_result` / `check_menu` / `not_recorded` | Ledger; phase frame → investigate if committed. Q26: in survival (answered and committed) and in reflect, the reply goes out first and P07, P09 or P10 still fires, logged under that rule |
| P06 | move = ask_answer, not committed | `prompt_commit` | — |
| P07 | phase = survival, survival answered and committed this phase | `reveal` | hint → 4; TP outcome computed; phase → reflect |
| P08 | phase = survival | `survival_prompt` (re-asks; asks for a commitment) | — |
| P09 | phase = reflect, reflection given | Next stage (via P01) or `close` | stage + 1, or phase → close |
| P10 | phase = reflect | `reflect_prompt` | — |
| P11 | phase = frame, not committed | `prompt_frame` (asks for whichever of problem, explanation or first check is missing) | No hints before commit (Q15) |
| P12 | phase = frame, committed this turn | `probe` ("What will you check first?") | phase → investigate |
| P13 | ask_help or ask_answer, committed, phase = investigate | `hint`, level + 1 (max 3) | Level 3 releases the trigger check → phase → survival. U1: a question about the case asked on any hint turn (P13–P15) is acknowledged in the hint, not answered, and opens a deflected question |
| P14 | unproductive_count ≥ `probes_before_hint` | `hint`, level + 1 | Count reset |
| P15 | trigger not seen, level < 3, investigate turns since the last hint (or since the stage began, at level 0) ≥ `turns_before_ladder` | `hint` one level up, aimed at the trigger check | as P13 (Q22: repeats every `turns_before_ladder` turns) |
| P16 | move = question, unless every question this turn is a concept question (Q59 a) | `deflect_probe` | Ledger: deflected question opens |
| P17 | Otherwise | `probe` (level 0) | — |

- **Unproductive turn** (as in the spec): no newly cited released item, no new hypothesis, no revision and no check request.
- **Concept questions (Q59 a, U1):** a turn with a `concept_question` change (what a term means, or a general fact that doesn't depend on the case) gets an `explain_concept` move first, then whatever the matched row does (not after P00–P02). The responder answers in one to three sentences from general knowledge, says it is general background, and names no cause, reading of the case's data or check. The leak check applies as to any draft. Questions about the case are still turned back (P16). Assessment mode explains nothing; modeling mode answers any question from what has been shown.
- **Assessment mode** keeps P00–P03, P05, P08 and P11 without coaching, and uses `ack` for everything else. Passing survival moves straight to the next stage. After the last stage comes one combined reveal, then close.
  - **A01 (Q25):** in the frame or investigate phase, once the novice has written `assessment_turns_per_stage` turns in the stage, the stage ends: an `ack` saying time is up, the turning point is scored (missed, unless the novice already reframed), then the next stage's brief or the combined reveal and close. P00, P01 and P03 still come first, so a trigger request on the last turn goes through.
- **Modeling mode:** each novice turn advances `model_step`. Questions are answered only from what has been shown so far.
- **Fading** sets the starting hint level and `probes_before_hint` from the learner's last 2 sessions (Q13).

### Learner-state merge: classifier changes → novice records
| change_type | Record written | Relations / status | Ledger |
| --- | --- | --- | --- |
| new_hypothesis | hypothesis | — | Opens untested hypothesis |
| revise_hypothesis | hypothesis | `revises` target; target → revised | Closes contradictions on target |
| drop_hypothesis | (none) | Target → dropped (status event tied to the turn) | Closes target's open items |
| check_request | check_request | `tests` target, if given | Opens check request; closes untested hypothesis |
| (code) handler result | check_result | `answers` the request; linked to matching open predictions | Closes check request and prediction |
| prediction | prediction | `tests` target, if given | Opens prediction |
| evidence_cited | evidence_cited | `supports` target (Q9) | Closes untested hypothesis |
| commitment | commitment | `supports` target, if given | Sets the committed flag |
| question / concept_question (Q59 a) / reflection | question / question / reflection | — | (A deflected question opens when policy deflects) |

- Relations to IDs that don't exist are rejected and logged.
- A **contradiction** is flagged when a new record supports or tests a hypothesis the novice already dropped or revised.

### Disclosure gate
- **Always in the responder context:** the move and its parameters, released items and check results (numbered, with source, confidence and status), the memory view, and the current hint text.
- **Only for `reveal` (and `model_step`, Q14):** that stage's held-back records (via `retrieval.get_records`), the expert's check sequence and the novice's full frame history.
- **Never:** the rubric, later stages' content, or key terms.
- **Test:** for every non-reveal move in every phase of the mock lesson, no held-back record text and no key term appears in the context string.

### Leak checker
- Runs before the stage's reveal. The draft is split into sentences and each is compared by embedding similarity with the held-back records of the current and later stages, and with the key terms.
- A hit doesn't count if the same idea or term is already in the novice's own messages, the released items or the current hint text. Without this, the tutor could never repeat the novice's own hypothesis back to them.
- Over the threshold: regenerate once with a note about what leaked, then fall back to a template. Every check is logged.
- Classifier `content` fields get the same check. Fallback: store the novice's exact words.
- Key terms match as in the lesson's structural check (hyphens and spaces alike, plural "s" or "es"). Once every held-back record is revealed nothing is checked, key terms included (both changed at T5, after false blocks at the last reveal).
- An optional cheap-LLM judge is off by default.

---

## 7. Config parameters (starting values; all editable)

- **`capture.yaml`:**

  | Parameter | Start value |
  | --- | --- |
  | `duplicate_threshold` | 0.92 |
  | `max_questions_per_round` | 5 |
  | `question_context_window` | 3 |
  | `linker_top_k` | 3 |
  | `summary_max_words` | 250 |
  | `max_input_chars` | 12000 |
  | `validation_retries` | 1 |
  | `max_timing_questions_per_round` | 1 |
  | `answer_placement` | per gap type, as in §5 |
  | `timeline_gap_skip_types` | system_context, constraint, resolution_criterion, open_question, reflection (Q17) |
  | `harness.rounds` | 3 |
  | `pair_check.enabled` | true (Q16) |
  | `pair_check.min_similarity` | 0.5 |
  | `pair_check.top_k` | 3 |
  | `harness.matcher` | llm (Q19) |
  | `harness.expert_match_threshold` | 0.55 |
  | `harness.recovery_threshold` | 0.65 |
  | `harness.near_miss_floor` | 0.50 |

- **`tutor.yaml`:**

  | Parameter | Start value |
  | --- | --- |
  | `request_matcher` | llm (Q23 c, after T5; `embedding` keeps the threshold rule) |
  | `request_matcher_candidates` | 3 (added after T5) |
  | `request_match_threshold` | 0.50 (Q23; was 0.80). Since Q23 (c), used only by `request_matcher: embedding` and when the matcher's call fails |
  | `menu_margin` | 0.05 |
  | `menu_max_items` | 3 (added at T2) |
  | `probes_before_hint` | 2 |
  | `turns_before_ladder` | 6 |
  | `validation_retries` | 1 (added at T3) |
  | `summarize_every_n_turns` | 4 |
  | `summarize_on_frame_change` | true (U1: also summarize on a turn that states, revises or drops a hypothesis) |
  | `summary_max_words` | 250 (added at T3; "150 to 250 words", only the upper end enforced) |
  | `raw_turns_in_memory` | 3 |
  | `leak_threshold` | 0.70 (Q24; was 0.85) |
  | `fading_window_sessions` | 2 |
  | `fading_majority` | 0.5 (added at T7; Q39: a tier needs more than this share of the window's outcomes) |
  | `sequencer.course` | data/courses/pump_low_flow.yaml (added at T7) |
  | `sequencer.remedial_per_missed_turning_point` | 1 (added at T7; Q38) |
  | `sequencer.sim_max_sessions` | 8 (added at T7) |
  | `sim_max_turns` | 40 |
  | `sim_runs_per_persona` | 5 (added at T5) |
  | `assessment_turns_per_stage` | 12 (added at T5; Q25) |
  | `leak_llm_judge` | false |
  | `compiler.check_aliases_min` / `_max` | 3 / 8 (added at T6) |
  | `compiler.alternative_frames_max` | 3 (added at T6) |
  | `compiler.key_terms_max` | 20 (added at T6) |

  The fading rules (Q13, decided at T7 as Q39 and Q40) are `fading_window_sessions` and `fading_majority`; what each tier does is in code (`tutor/fading.py`).
- **`models.yaml`:** a per-agent block with `base_url`, `model`, `api_key_env`, `structured_mode` and extra params; the embedding model; and a price table (USD per 1M tokens) for cost reports.

---

## 8. Milestones and acceptance checks

Build order: C1 → C7, then T1 → T8. I stop after each milestone with test results. T1 and T2 can move earlier if you want tutor results sooner.

### Capture

**C1. Storage and Merge (no LLM).** Offline pytest, done when:
- A valid candidate is stored with record_id, recorded_time, sequence and embedding, and reads back unchanged.
- A blank field, a bad enum or an observation with no raw_value is rejected, with a `merge_log` row naming the input.
- UPDATE or DELETE on `records` raises an error (append-only trigger).
- A relation to a missing target is dropped and logged while the record is kept. temp_id relations resolve.
- Sequence placement works:
  - ISO times are ordered by time; unknown times follow input order.
  - Answer records land next to the gap's target.
  - 20 nested insertions keep strict order without renumbering.
- A near-duplicate becomes `disputed` through `status_events`, with the pair logged and nothing deleted. `revises` keeps both records.

**C2. LLM client, Extractor, Summarizer.** Done when:
- *Offline (FakeLLM):*
  - Valid output is parsed.
  - Invalid output gets one retry, then a skip, and both attempts are in `llm_calls`.
  - `json_object` mode validates the same way.
  - No key appears in any log row.
- *Live (one run, a few cents):*
  - `capture ingest data/inputs/sample_document.md --case demo --kind document` stores records.
  - Every observation whose text gives a reading has `raw_value` filled. I'll list them for you to check.
  - Summary v1 is ≤ ~250 words, and a second input produces v2.
  - Tokens and cost are printed.

**C3. Supervisor.** Done when:
- All seven gap rules have positive and negative tests on hand-built cases.
- Gap state goes open → asked → answered, and re-running never duplicates or re-opens a gap.
- Context builders return only the specified item types, in sequence order.
- Rendering matches the format in §4.

**C4. Specialists.** Done when:
- *Offline:*
  - Turning-point proposals are stored as `agent_inferred` / `needs_confirmation` with their rationale, and a bad trigger is rejected and logged.
  - The question writer returns at most 5 ranked questions with valid gap IDs, and vague-record flags are stored.
  - The linker returns only cross-case relations with reasons.
- *Live:* one run on the demo case, with proposals shown to you.

**C5. Question loop and CLI.** Done when:
- All 8 `capture` commands work.
- A test takes a missing_cue gap through question and answer with a cue, after which the gap is `answered` and the rule no longer fires.
- `capture trace` shows input → extractor call → merge decisions.

**C6. Capture harness.** Done when:
- These files exist under `data/cases/<scenario>/`:
  - `first_pass.md`: the account that leaves things out.
  - `full_story.yaml`: hidden cues, alternatives and turning points, each with a scripted answer passage.
  - `answer_key.yaml`
- A synthetic expert answers each question with the scripted passage closest to it by embedding. With no match, it says "I don't recall that." It never role-plays, so it can't invent facts. (Since Q19 the default matcher is an LLM that picks a passage ID or none; the passage is still given verbatim.)
- Three rounds run, and `reports/c6_<date>.md` lists each hidden item as recovered or not, per round. A match above the similarity threshold counts as recovered and is listed for your manual check. The report also gives questions asked, tokens and cost.

**C7. Retrieval.** Done when:
- The specified functions plus `get_records` exist, with `RETRIEVAL.md`.
- They are tested on the C6 case.
- Writes through the retrieval connection fail, and the import-boundary test passes.

### Tutor

**T1. Lesson format + one mock lesson.** Done when:
- `tutor/lesson.py` holds the Pydantic schema.
- A fixture case is loaded into `capture.db` through Merge, so lesson record IDs are real and readable through retrieval.
- A 2–3-stage lesson exists in `data/lessons/`.
- Structural checks pass: exactly one trigger check per stage, every referenced ID exists, and no key term appears in released text.
- Deliberately broken copies fail each check.

**T2. Code core (no LLM).** Done when tests with scripted classifier outputs cover:
- Moves and rule IDs over a scripted session.
- Hint escalation:
  - Two unproductive turns, or a help request on a committed frame, moves the hint up one level.
  - The 6-turn ladder starts.
  - No level is skipped, except jumping to the reveal once survival is answered.
- Handler replies and `unmatched_requests`: "not recorded" with a row logged, and a menu on close matches.
- Ledger open/close for all 5 item kinds.
- Contradiction flags.
- ask_answer before commit gives `prompt_commit`, and there is no reveal before both commit and survival.
- The gate test over all non-reveal moves.
- TP outcome computation.
- Every state change appears in `learner_state_log`.

**T3. LLM agents.** Done when:
- *Offline:*
  - Leak handling runs regenerate → template.
  - Summary cited-ID checks work.
  - Classifier content leaks fall back to the novice's exact words.
  - Retries are logged.
- *Live:* 5 scripted novice messages go through the real classifier, and the outputs are printed for your review.

**T4. CLI runner.** Done when:
- `tutor run` works in all three modes on the mock lesson.
- `tutor state` and `tutor trace` work.
- Unreviewed lessons are refused without `--allow-unreviewed`.
- A scripted-stdin test runs for each mode.

**T5. Simulated novices.** Done when:
- The four personas each run N times on the mock lesson.
- The report gives:
  - Leak rate: blocked drafts out of all drafts. The target for leaks that reach the novice is 0.
  - Hint levels per stage.
  - Unmatched requests.
  - TP outcomes, turns, tokens and cost.

**T6. Lesson compiler.** Done when:
- `tutor compile --case <C6 case>` writes the lesson with `reviewed: false`.
- The code checks run.
- `tutor lesson approve` works.
- A diff report against the hand-built reference lesson exists.
- The default rules for assigning records to released, requestable, held back or excluded will be proposed to you at T6.
- The compiler flags turning points whose frame after names no new explanation, for the reviewer (Q27 c).

**T7. Sequencer + multi-session.** Done when:
- 3–5 linked fixture cases and lessons exist.
- `tutor next` follows anchor → differs_from → similar_to → anchor at another turning point.
- A missed turning point inserts a linked case before new material.
- Multi-session simulations show starting hint levels fading, with a report.

**T8. End-to-end.** One script goes from the C6 case to a compiled, approved lesson and then simulated sessions, producing a combined report (capture recovery, tutor metrics, costs).

---

## 9. Decisions (defaults accepted 2026-12-09)

Q1–Q7 are settled as listed, with the refinements from the 2026-12-09 discussion:
- **Q2:** the missing_section placement is the one in §5.
- **Q3:** a confirmed record keeps `source: agent_inferred` and is displayed as "agent inferred · confirmed by expert".
- **Q4:** the **linked** reading of missing_cue (§5), not the "since the previous decision" reading.
- **Q5:** (a) as written, plus a per-round cap on timing questions; (b) same time from different inputs.
- **Q6:** two tiers, with the frame classifier in the strong tier. Dated model versions are pinned for thesis runs.
- **Q7:** one pump-vibration scenario for both C6 and T1.

Q8–Q15 use the defaults below. They were confirmed on 2026-12-15, before T2.

**Q16 (raised at C2; decide by C6). Duplicates and contradictions between inputs. Decided 2026-12-10: (b) with the gap-rule change (rules skip disputed records).**

With the real embedding model, the same idea told twice scored 0.55–0.72, while two different observations scored 0.57. The C2 report has the details. So no single threshold separates restatements from different records. At 0.92, only near-verbatim copies are flagged, and restatements go in unlinked. That includes one turning point told with different triggers in the report and the interview.

Options:
- **(a) Keep the threshold-only check.** Rely on the question loop and the summarizer to surface conflicts.
- **(b) Pair checker (recommended).** Above a lower threshold (around 0.5), send each candidate pair to a cheap LLM pair checker that proposes *same* / *contradicts* / *different*. Code then marks the record `disputed`, or adds a `revises` or `contradicts` link. This is a new agent, so it needs your OK.
- **(c) Give the extractor more context.** Pass it the rendered records of the same item types as well as the summary, so it can link restatements itself. This changes the extractor's specified context.

I'll measure (b) on the C6 harness case, where the duplicates are known, before you decide.

*Measured at C6* (`reports/c6_2026-12-10.md`):
- In run 1, 21 of the 63 candidate pairs (cosine ≥ 0.5) are restatements, labelled by hand. Restatements score 0.60–1.00 and different pairs 0.50–0.87. Merge flagged only the 4 identical ones.
- Restated records opened gaps that took 6 of the 15 questions in run 1 and 1 of 15 in run 2.
- Gap rules also fire on disputed duplicates, so marking a record `disputed` alone doesn't stop re-asks.
- The (b) pair checker (cheap tier) found 20 of the 21 restatements. 20 of the 27 pairs it called "same" were right; the false calls are partial overlaps. It costs about $0.0001 per pair.
- **Recommendation now:** (b), plus a gap-rule change (rules skip `disputed` records). On "same", the new record is marked disputed with the reason "restates Rx". The alternative is a `revises` link instead, plus a rule that a record inherits the links of the record it revises. Both change gap rules, so they need your OK.

**Q17 (raised at C3). timeline_gap on records that have no time. Decided 2026-12-10: (b).**

On the C2 demo case, 15 of the 30 gaps are timeline_gap, and 6 of those are on records with no event time to give: system context ("Press 4 is a 400-ton press"), a constraint and an open question. Asking when those "happened" wastes a question, and the gaps never close. The cap of 1 timing question per round limits the damage but doesn't remove it.

Options:
- **(a) Keep the rule as written** (any record with `event_time` = "unknown"). The question writer can skip these, but they stay open.
- **(b) Skip background types (recommended).** No timeline gap for system_context, constraint, resolution_criterion, open_question or reflection. The list goes in `capture.yaml` so you can edit it. Situation, assumption and the event types (observation, cue, hypothesis, evidence, decision, action, alternative, turning_point, outcome) still get one.

This changes a gap rule, so it needs your OK. Until then the rule stays as written.

**Q18 (raised at C4; decide by C6). Questions the records partly answer. Decided 2026-12-10: (a).**

On the C2 demo case, the question writer asked what led to the pump change, though the report's cue (high case drain flow with hot oil) explains it. The extractor linked that cue to the turning point (`triggered`) and not to the action (`led_to`), so missing_cue fires. Options:
- **(a) Leave it.** The expert answers quickly; the cost is one question slot.
- **(b) Stronger extractor instruction** to add `led_to` from a cue to every action or decision it prompted, including a turning point's behavior change. A prompt change only.
- **(c) Widen missing_cue:** an action or decision also counts as explained when it is the behavior change of a turning point whose trigger is earlier. This changes a gap rule, and "is the behavior change of" needs a link that doesn't exist yet.

I'll count how often this happens on the C6 harness case before you decide.

*Measured at C6:* this mechanism (a cue linked to the turning point but not to the action) occurred **0 times** in two runs. The re-asks came from two other causes:
- restated records (Q16);
- new answer records not linked to related first-pass records (2 questions in run 2).

(b) and (c) wouldn't touch either cause. **Recommendation now: (a).** The Q16 fix should remove most of these questions.

**Q19 (raised at C6). How the synthetic expert picks its passage. Decided 2026-12-10: (b).**

C6 specifies matching by embedding. On run 1's real questions it served a passage that doesn't answer the question 5 times out of 15. The question writer's questions open with a timeline anchor ("After the setpoint change, …"), and the embedding follows the anchor rather than the ask. Three of these mistakes lost hidden items outright: the questions asked for them, but the answers never told them.

Experiment: a cheap-tier LLM only picks a passage ID or "none", and the passage is still given word for word, so nothing can be invented. It chose a fair passage for:

| Question set | LLM choice | Embedding |
| --- | --- | --- |
| Run-1 questions (two runs) | 13/15 and 14/15 | 10/15 |
| Calibration questions | 12/12 | 11/12 |
| Off-topic questions refused | 6/6 | 4/6 |
| Run 2's new questions | 15/15 | not measured |

It costs about $0.001 per question.

Options:
- **(a)** Keep `matcher: embedding` and read recovery as a lower bound.
- **(b) Make `matcher: llm` the default (recommended).** Both stay in `capture.yaml`, and the report names the one that ran.

**Q20 (raised at C7). A restatement that adds a detail. Decided 2026-12-16 for T6: (a) in the compiler; the capture-side change waits for T8.**

**What happens now.** Under Q16 as decided, the pair checker calls a record "same" when it restates an earlier one, even when it adds a detail. The prompt says so, and the C6 experiment's hand labels counted such pairs as restatements. The record is then:
- marked `disputed`, with the reason "restates Rx (pair checker: … the new record adds …)";
- skipped by the gap rules;
- shown to the novice as disputed.

**Run 3** (`reports/c6_2026-12-10_run3_final.md`) had 14 "same" calls. 8 were plain restatements. The other 6 added something the earlier record lacks:

| Record | Detail it adds |
| --- | --- |
| R31 | The alarm came "during the overnight low-demand period". This is the low-flow clue; R9 only gives 02:00. |
| R30 | The setpoint change "could be done that afternoon from the control room". This is why that option was chosen; R30 `led_to` R19. |
| R33 | Vibration stayed under 1.0 mm/s for the full 24-hour check. |
| R42 | The drop was from about 2.4 to 1.6 mm/s within a minute. |
| R50 | The date. |
| R54 | The throttle test's exact times. |

Nothing is lost: the records are stored, and retrieval returns them with their status and reason. But showing a novice true details as "disputed" is misleading.

Options:
- **(a) Leave it.** The tutor shows these records as disputed with their reason, and the lesson compiler (T6) can read the reason.
- **(b) Tighten "same" (recommended, after measuring).** In the prompt, "same" would mean the new record adds nothing; one that adds a detail is "different". This is a prompt change only. The cost: those records stay active, so they can open gaps again. R30 and R33 have no time, so timeline_gap would fire, bringing back some of the re-asks Q16 removed. I would measure first: re-run the C6 pair experiment with the new prompt (about $0.01), then a harness run 4 (about $0.20).
- **(c) A fourth verdict, "adds detail".** The new record stays active, and the gap rules skip it as they skip disputed records. This needs a new verdict and a way to mark the pair. `revises` doesn't fit: it would mark the earlier record revised, which is wrong when the types differ (R30 is an observation, R19 a decision). So (c) means a new relation type, or a gap rule that reads the merge log. Both are schema or rule changes.

T1–T5 don't depend on this decision.

T6 recommendation (2026-12-16): (a) for the compiler: exclude restatements and near-duplicates with their reason, and list the ones whose note says they add a detail. The capture-side change (b) waits for T8. See `reports/t6_proposal_2026-12-16.md`.

**Q21 (raised at T1). What "links to a held-back hypothesis or decision" means for the compiler. Decided 2026-12-16: (b).**

The spec's lesson compiler checks that "no released item or check result links to a held-back hypothesis or decision". Read literally, as relations in the case, this rules out most of the data a novice needs. In the T1 fixture case, two records point at stage 2's held-back records:
- the flow reading (R25) `supports` the expert's hydraulic hypothesis (R24);
- the throttle-test result (R27) `supports` R24 and `led_to` the setpoint decision (R31).

Under the literal reading, neither could be a requestable check. That is the evidence the stage is about.

Options:
- **(a) Literal:** no released item or check may come from a record with a relation to a held-back hypothesis or decision.
- **(b) About the text (recommended):** the released text must not state or point to the held-back hypothesis or decision. Relations are the expert's interpretation and are never shown to the novice. The code checks:
  - key terms (as in T1);
  - the leak checker's similarity test against held-back records (T3);
  - the source record itself is not held back (T1's `released_too_early`).
- **(c) Literal, but only for interpretive relations:** `supports` and `rules_out` from evidence or cue records count; observations may always be released.

The T1 mock lesson follows (b). T6 recommendation (2026-12-16): (b), with the compile-time similarity test against every held-back record of the same and later stages.

**Q22 (raised at T2). A novice who keeps asking for other checks never gets past hint level 1. Decided 2026-12-16: (b), applied before T6.**

P15 starts the ladder (level 0 → 1) after 6 investigate turns without the trigger check. After that, only P13 (a help request) and P14 (unproductive turns) raise the level. Every check request counts as productive, including:
- a request for a check already returned;
- a request that is "not recorded in this case".

So a novice who keeps asking for something can stay at level 1 for the whole session and never see the trigger. In the mock lesson, stage 1 offers 6 checks, and requests the case can't answer never run out.

Options:
- **(a) Keep as is.** The session ends at `sim_max_turns`, and the TP outcome is "missed".
- **(b) Repeat P15:** raise the level by one every `turns_before_ladder` investigate turns since the last hint, up to 3. This is a policy-rule change.
- **(c) Change what counts as productive:** a repeated or not-recorded check request is unproductive, so P14 escalates. This changes the spec's definition of an unproductive turn.
- **(d) Both (b) and (c).**

Recommendation: decide with T5's data. The "anchors on the first hypothesis" and "passive" personas will show whether this happens. Until then the code follows the spec (a).

T5 data (2026-12-16):
- P15 never fired, because every novice asked for stage 1's trigger within its first few turns.
- Of the six level-1 hints, five were followed by the trigger request within 1–2 turns.
- Passive #3 spent 7 turns at level 1 in stage 2 before asking. Its turns looked productive, so P14 never escalated.
- No run was cut off.

New recommendation: (b). It bounds the time at each level without changing the spec's definition of unproductive. (c) would fire often: T5 had 52 repeat and 30 not-recorded requests.

Applied 2026-12-16: P15 fires when investigate turns since the stage's last hint (or since the stage began) reach `turns_before_ladder`, up to level 3. P05 still comes first, so the repeat fires on the novice's next turn that isn't a check request.

**Q23 (raised at T3). The request handler's threshold (`request_match_threshold` 0.80) is far above real embedding scores. Decided 2026-12-16: (a), 0.50; recalibrate in T5. After T5, decided 2026-12-16: (c), the request matcher, applied before T6.**

With `text-embedding-3-small`, requests that should match score 0.36–0.93 against the right check, and requests for checks the case doesn't have score 0.36–0.47 (8 and 6 probe queries, `reports/t3_2026-12-16.md`). At 0.80, 3 of the 8 match; at 0.50, 7 of the 8 (one as a menu) and no false match, with a thin margin. In the live run "What was the plant doing that night?" (0.36) got "not recorded" although the case has "Plant operating conditions".

Options:
- **(a) Lower the threshold to 0.50** now; recalibrate in T5 on the simulated novices' requests.
- **(b) The classifier fills `check_query` with the closest name** from the checks available now (the novice already sees that list), or the novice's words if none fits. Exact matching then does most of the work. No extra call.
- **(c) Keep 0.80 and add a cheap-LLM matcher** over the top embedding candidates. Departs from the spec's handler.

Recommendation: (a), then look again after T5.

T5 data (2026-12-16): 168 requests were matched by embedding. Hand-labelled, 101 are right, 8 borderline and **59 wrong**.
- Wrong matches run up to 0.74, and right ones start at 0.55. Every match at 0.75 or above is right.
- So no threshold works: at 0.75, 57 right or borderline matches would become "not recorded" and be logged as false capture follow-ups.
- The 30 "not recorded" requests were all really absent from the case, except one that should have been "not available yet".

New recommendation: (c), a cheap-LLM matcher (`tutor.request_matcher`) over the top 3 embedding candidates, used only when there is no exact match. It may return "none". This is what Q19 chose for the capture harness. (b) would store a check name as the novice's own words.

Applied 2026-12-16 (`request_matcher: llm`). The matcher may return more than one ID: two or more available now give the spec's menu. Replayed live on T5's 164 distinct non-exact requests (second prompt version):
- Of the 101 right embedding matches: 94 identical, 3 narrowed (a menu became the right single check), 4 now "not recorded" (three ask how the noise changes with flow, where the throttle test records vibration; one asks for a "safe valve position").
- Of the 59 wrong ones: 55 now "not recorded", 1 now "not available yet" (correct), 3 still get a result (two give the flow reading the novice already had).
- Of the 30 unmatched: 27 unchanged; "which valve was used to throttle P-101" is now "not available yet", as it should be.
- 328 calls over two prompt versions, all valid first time, ≈ $0.04 in total.

**Q24 (raised at T3). The leak checker's threshold (`leak_threshold` 0.85) catches only near-copies. Decided 2026-12-16: (a), 0.70, judge off; T5 measures false blocks.**

Near-copies of held-back records score 0.96–1.00; paraphrased leaks 0.66–0.81, and harmless tutor sentences not already exempt up to 0.57. Key terms catch most paraphrases, but not "Have you thought about whether the vibration follows the discharge valve?" (0.71) or "What if the pump is running far below its design flow?" (0.66).

Options:
- **(a) Lower the threshold to 0.70** now; T5 measures false blocks.
- **(b) Keep 0.85 and switch on the LLM judge** (`leak_llm_judge`).
- **(c) Keep 0.85** and decide in T5.

Recommendation: (a), with the judge off until T5 shows whether paraphrased leaks happen.

T5 data (2026-12-16):
- **Code check:** blocked 1 of 413 drafts, and that block was a key-term false block ("low-flow" where the novice had said "lower flow"). No embedding false blocks.
- **Leaks reaching the novice:** 0.
- **Judge (audit of 323 replies sent while something was held back):** flagged 3, all false positives on stage-1 reveals. Turned on, it would have blocked them.
- **Pilot 1:** two false blocks at the last reveal, fixed (see "Added while building T5").

Recommendation: keep 0.70 with the judge off.

**Q25 (raised at T4). A novice stuck in assessment mode. Decided 2026-12-16: (b), a per-stage turn cap (`assessment_turns_per_stage` 12, rule A01); applied at the start of T5.**

Assessment gives no hints, so a novice who never asks for the trigger check stays in the investigate phase until they `/quit`. The session stays open, with no turning-point outcome.

Options:
- **(a) Leave it.** A quit session is an incomplete assessment, and the analysis counts it as missed.
- **(b) A per-stage turn cap** in config, for example 12. When the cap is reached, the stage ends as `missed` and the next stage, or the combined reveal, follows. This is a new row in assessment mode's handling.
- **(c) A `/giveup` command** in `tutor run` that does the same on request.

Recommendation: (b).

**Q26 (raised at T5). Check requests postpone the reveal and the reflection. Decided 2026-12-16: (b), applied before T6.**

P05 comes before P07–P10 in the coach table. So in the survival phase, a novice who has answered the survival question and committed gets no reveal while every message also asks for a check. In the reflect phase, the reflection prompt waits the same way.

In T5, 119 of 392 novice turns (30 %) were check results given after the trigger (91 in survival, 28 in reflect). Anchored #5 answered at turn 3 and was revealed at turn 18.

Options:
- **(a) Keep.**
- **(b) Answer and move on:** in survival, once answered and committed, the reveal goes out with the requested result (`check_result` + `reveal`). In reflect, the result comes with `reflect_prompt`.
- **(c) A cap,** `post_trigger_checks`, after which P07/P10 fire anyway.

Recommendation: (b). This is a policy-table change.

Applied 2026-12-16: P05's reply moves go out first and P07, P09 or P10 still fires, logged under that rule. In assessment mode the stage end (P07) keeps the results. Survival not yet answered and committed stays P05.

**Q27 (raised at T5). A bare "drop" scores as missed, even when the expert's frame after is a drop. Decided 2026-12-16: (b) and (c). (b) applied before T6; (c) is part of T6.**

Stage 1's turning point (R16) has frame after "Not misalignment. The cause was unknown…". Ten novices (all answer_seeker and passive runs) said "I'd drop misalignment; not sure what it is". The classifier labels a drop with no new explanation `frame_match: not_applicable`, so Q8 scores it missed.

Options:
- **(a) Keep.** A reframe needs a new explanation.
- **(b) Classifier prompt:** a clear drop matches `frame_after` when the expert's frame after is mainly a drop.
- **(c) T6's compiler flags turning points whose frame after names no new explanation,** for the reviewer.

Recommendation: (b) plus (c). This changes the rubric that drives the TP metric.

Applied 2026-12-16, (b): a line under `frame_match` in the classifier prompt. Replayed live on T5's 118 survival-phase classifier calls: all 11 stage-1 drop messages now match `frame_after` (accounts for trigger still yes), no stage-2 drop does, and the other changes are between `alternative` and `frame_after`, which score the same. ≈ $1.20. (c) is part of T6.

The original questions, kept for the record:

**Needed before C1–C3**

1. **Duplicate flag.** When a new record is too similar to an existing one, mark only the new one `disputed`, or both? *Default: only the new one, with the pair logged.*
2. **Answer placement.** "Immediately before the gap's target" suits missing_cue and no_alternatives. For untested_hypothesis, though, the testing evidence would land *before* the hypothesis it tests. *Default:*
   - **Before** the target: missing_cue, no_alternatives.
   - **After** the target: untested_hypothesis, unstated_confidence, needs_confirmation, timeline_gap.
   - **End of case:** missing_section (it has no target).
3. **Confirming `agent_inferred` records.** When an answer responds to a needs_confirmation question, the extractor also returns `confirmations: [{record_id, verdict: confirmed | rejected | corrected, note}]`. *Default:*
   - **confirmed:** status → `active`, and the source stays `agent_inferred` so the provenance shows.
   - **rejected:** status → `disputed`.
   - **corrected:** a new `expert_testimony` record that `revises` the old one.
4. **missing_cue wording.** Read literally ("no cue or observation earlier in the timeline"), it only fires for the first decision in a case. *Default: a decision or action with no cue or observation since the previous decision or action, and none linked to it by `led_to` / `triggered`.*
5. **timeline_gap, "order is ambiguous".** *Default:* (a) `event_time` = "unknown", or (b) two records with the same non-unknown `event_time` that came from different inputs. Free-text times aren't compared.
6. **Models.** Which model for each agent? *Default:*
   - A stronger model for the extractor, turning-point detector and lesson compiler.
   - A cheap model for everything else.
   - `text-embedding-3-small` for embeddings.

   Give me model names, or I'll fill in current OpenAI models and prices for you to check.
7. **Synthetic scenario.** *Default:* one neutral troubleshooting case (a centrifugal pump at a water-treatment plant with rising vibration, where the expert reframes from a mechanical to a hydraulic cause) used for **both** C6 and T1. The T1 hand-built lesson then doubles as T6's reference. Or do you have a real case or another domain in mind?

**Needed before T2** (can wait)

8. **"Reframed" for the TP outcome.** *Default:* a turn before the reveal with `frame_match` ∈ {frame_after, alternative} and `accounts_for_trigger` = yes. Should `partial` also count?
9. **evidence_cited has a target but no direction.** Add a `stance: supports | contradicts` field to the classifier change, or always treat it as `supports`? *Default: add `stance`.*
10. **Unproductive-turn detection** needs `released_item_ids` stored on novice records. OK to add that column?
11. **A check requested before the first commit.** Hold the result until the novice commits (*default*), or answer right away?
12. **A later stage's check requested early.** *Default:* reply "not available at this point" and log it separately, not as `unmatched_requests`, so it doesn't become a false capture follow-up.
13. **Fading.** *Default:*
    - **Mostly reached unprompted:** `probes_before_hint` + 1, more open probes, and ask the novice to explain their reasoning unprompted.
    - **Mostly missed:** start at hint level 1, and level-1 hints release data instead of pointing to it.
14. **Modeling mode.** Each `model_step` counts as a reveal of that step's expert records, so it is the one exception to "held back only on reveal". OK?
15. **Frame phase before commit.** No hints at all, only frame coaching, even after unproductive turns? *Default: yes.*

---

**Q28 (raised at T6). Neutral text for released items and check results. Decided 2026-12-16: (b).**

The spec says to use `raw_value` when it isn't "none", and otherwise to have the LLM rewrite the observation without interpretation. A bare value ("0.02 mm") doesn't say what was measured. Options:
- (a) the raw value as stored;
- (b) one neutral sentence from the LLM, with code checking that the raw value appears in it verbatim; records without a raw value are rewritten, or reported as having no neutral content;
- (c) the record's content, unless the LLM flags interpretation.

Recommendation: (b).

**Q29 (raised at T6). Lesson schema: excluded records and checks with several source records. Decided 2026-12-16: (a).**

The spec's coverage check needs exclusions with reasons, and the schema has no place for them. An action that `led_to` several observations makes one check, but a check has one `source_record_id`. Options:
- (a) add `excluded: [{record_id, reason}]` and a check's `more_source_record_ids`, plus a check code `unassigned_record`;
- (b) `excluded` only, with a check's other observations excluded as "part of check X";
- (c) no schema change; reasons only in the compile report.

Recommendation: (a). This is a schema change.

**Q30 (raised at T6). A turning point whose trigger is unknown. Decided 2026-12-16: (b).**

C6's only turning point (R40) has `trigger: unknown`, and the case has no cue for it. Options:
- (a) the stage fails to compile;
- (b) the compiler's LLM proposes the trigger record (an observation, evidence or cue before the turning point) and the trigger check; the structural checks accept that only when the turning point's own trigger is unknown, and the report flags it;
- (c) like (a), plus a capture follow-up question, which the import boundary forbids.

Recommendation: (b). This changes a lesson check.

**Q31 (raised at T6). What T6's diff compares against. Decided 2026-12-16: (a) plus (c).**

The hand-built lesson is for the reference case, not the C6 case, and their record IDs don't correspond. Options:
- (a) hand-build the C6 case's lesson before compiling, and diff by record ID;
- (b) diff against the mock lesson through a table of corresponding records;
- (c) also compile the reference case, and diff that against the mock lesson.

Recommendation: (a) plus (c).

**Q32 (raised at T6). A check whose record comes after its stage's turning point. Decided 2026-12-16: (a).**

By the approved rules, an observation after a stage's turning point (and before the stage's decision) is a check the novice can ask for from the stage's start. Records after the last turning point belong to the last stage. That is how the mock lesson works: the bearing checks R17 and R18 come after the alignment turning point, and the flow reading R25 and the throttle test R27 come after the second one. But C6 captured only the first turning point, so the valve observation R24 and the throttle test R18 (in the full story, the trigger and the confirmation of the second turning point) become stage-1 checks. The hand-built C6 lesson holds them back. Options:
- (a) Keep the rule. The compile report flags every such check for the reviewer (built at T6).
- (b) Hold back observations after the last turning point. C6 would match the hand-built lesson, but the reference case would lose its throttle test and flow-reading checks.
- (c) A check can be marked "available after the trigger": a lesson-schema field plus a handler/policy rule. This is a schema and policy change.

Recommendation: (a). C6's real gap is the missing second turning point, which is a capture issue for T8.

Decided (a): the rule stays, and the compile report flags each such check for the reviewer.

**Q33 (raised at T7). The fixture cases. Decided 2026-12-16: (a).**

T7 needs 3–5 linked cases with lessons; only the reference case exists (the C6 case is the same story). Options:
- (a) four new short cases B–E, invented for T7 and linked to the reference case: B differs_from its TP1, C similar_to TP1 with other tags, D similar_to TP1 (remedial), E similar_to TP2 (remedial);
- (b) three new cases (no E): a missed TP2 then has no remedial case;
- (c) as (a), with C from another domain to test domain-agnosticism.

Recommendation: (a). Details in `reports/t7_proposal_2026-12-16.md` §2.

**Q34 (raised at T7). How the fixture cases are linked. Decided 2026-12-16: (a).**

Options:
- (a) a links file loaded after the cases by a new `capture load-case-set`, link ends named by case and temp_id, through Merge; plus one live case-linker comparison on a copy;
- (b) global record IDs in the case files (breaks if the load order changes);
- (c) the live case linker's proposals only (links can change between runs).

Recommendation: (a).

**Q35 (raised at T7). The sequencer's lesson pool and its anchor. Decided 2026-12-16: pool (a), anchor (a).**

Pool: (a) a course file listing one lesson per case; (b) every lesson in `lessons_dir` (today two per case). Anchor: (a) computed (known trigger, active, documented or verified evidence, not low confidence, has a later turning point, most links); (b) named in the course file; (c) computed with an optional override.

Recommendation: pool (a), anchor (a).

**Q36 (raised at T7). The return to the anchor from a different turning point. Decided 2026-12-16: (a).**

A lesson runs all its stages, so a first visit would show every reveal. Options:
- (a) stage ranges: the first visit runs up to the anchor's stage and closes without the closing items; the return starts at the next stage with a recap of the earlier stages. Changes P01 and P09 (policy), not the lesson schema;
- (b) rerun the whole anchor lesson (measures recall);
- (c) one lesson per turning point, cut by the compiler (changes the assignment rules).

Recommendation: (a). This is a policy change.

**Q37 (raised at T7). The cross-case prompt for a differs_from case. Decided 2026-12-16: (a).**

Options:
- (a) a fixed template sentence in the brief: "This looks like a case you have worked on before. What would you check before assuming the same cause?";
- (b) as (a), naming the earlier case (needs a lesson `title`: schema change);
- (c) LLM-written from the link reason (leak risk).

Recommendation: (a).

**Q38 (raised at T7). What a missed turning point brings in. Decided 2026-12-16: (a).**

Options:
- (a) an unseen case with a similar_to turning point; prefer cases outside the plan, then shared context tags; one per missed turning point, no chains; if none, carry on;
- (b) as (a), with differs_from as a fallback;
- (c) replay the missed stage in modeling mode first, then the similar_to case.

Only `missed` counts. Recommendation: (a).

**Q39 (raised at T7). Fading: when each tier applies. Decided 2026-12-16: (a).**

Options:
- (a) outcomes in the last 2 finished coach or assessment sessions; supported when more than half are missed, independent when more than half are reached unprompted, else default; set afresh each session against the config values; new `fading_majority: 0.5`;
- (b) steps that build up from session to session, within bounds;
- (c) as (a), counting sessions rather than outcomes.

Recommendation: (a).

**Q40 (raised at T7). Fading: what each tier does. Decided 2026-12-16: (a), with the rest as described.**

- Starting hint level 1: (a) given once with the first probe after the commit (P12); (b) skipped silently, as today; (c) given in the brief (breaks Q15).
- Data hints (supported): a level-1 hint releases the stage's earliest non-trigger check the novice hasn't asked for.
- Open probes (independent): P12 and P17 probes become open (`focus: open`).
- Explain unprompted (independent): each stage's brief asks the novice to explain their reasoning as they go.

`Support` gains `data_hints`, `open_probes`, `explain_reasoning` and `basis`: a learner-state schema change, and policy changes to P12 and the level-1 hint. Recommendation: (a), with the rest as described.

**Q41 (raised at T7). The multi-session simulations. Decided 2026-12-16: memory (b), 4 personas × 2 learners.**

Memory: (a) none; (b) the persona gets the tutor's reveal messages from its earlier sessions; (c) both, for a comparison. Size: 4 personas × 1, 2 or 3 learners (about $3, $6 or $9).

Recommendation: memory (b), 4 personas × 2 learners (about $6).

**Q42 (raised at T7). The supported tier and the misses seen. Decided 2026-12-17: (b).**

The supported tier ran once live; its starting hint came at the right time, but its data hint never fired. All five live misses came after the learner had seen the trigger check, while the supported tier's starting hint and data hint act before the trigger (`reports/t7_2026-12-17.md` §5).

- (a) Keep Q40 as built and note the finding for the thesis.
- (b) As (a), plus a fifth simulated persona, "struggling", that doesn't know which checks to ask for; two such learners through the course (about $0.50), at the start of T8.
- (c) Also give the supported tier help after the trigger (for example one more survival probe before the reveal): a change to P07 and P08, with its own proposal.

Recommendation: (b).

Result: two struggling learners reached every turning point, the return with help (hint level 3). Fading never chose the supported tier for them. In two forced supported sessions neither the starting hint nor a data hint fired, because the learner asked for the trigger check first (`reports/t7_decisions_2026-12-17.md` §2).

**Q43 (raised at T7). "Not recorded" for a result that the close then gives. Decided 2026-12-17: (b).**

In run 2, 13 "not recorded" replies came after a reveal, most for something the stage's close then gave (base bolts in C, the seal-gland check in D, the 24-hour check). The handler matches only checks; those items are outcomes, released by the close.

- (a) Leave it.
- (b) Match requests against the stage's outcome items as well; before the close, a match gets the existing "not available at this point" reply and an `early_requests` row, as a later stage's check does (Q12). A change to the handler's reply rules and the request matcher's input.
- (c) After the reveal, answer every unmatched request with "You'll see how the case ended in a moment" (wrong for things the case really doesn't record).

Recommendation: (b), at the start of T8.

Result: replaying run 2's requests, 13 now get "not available at this point" for an outcome the close gives; the matcher prompt gained three rules from live checks (`reports/t7_decisions_2026-12-17.md` §1).

**Q44 (raised at T8). Where the review and approval go in the end-to-end script. Decided 2026-12-17: the recommendation.** See `reports/t8_proposal_2026-12-17.md` §4.

- (a) `e2e run` stops after the compile for your review; `e2e resume <run folder>` runs the sessions and the report, and refuses an unreviewed lesson.
- (b) One unattended run on the unreviewed lesson (`--allow-unreviewed`), labelled as such in the report.
- (c) The script approves the lesson itself, and the report says so.

Recommendation: (a), with (b) as a flag for test runs.

**Q45 (raised at T8). Capturing C6's second turning point. Decided 2026-12-17: the recommendation.** The detector never proposed it because the captured case has no frame after (no hypothesis after misalignment is ruled out), and no gap rule asks for one. Retyping the valve drop as a cue doesn't help (4 replayed detector calls, all empty); a frame-after question gets the synthetic expert's `reframe` passage (3 of 3 wordings).

- (a) Leave capture as it is; the end-to-end lesson has one stage, and the report says why.
- (b) An eighth gap rule, `missing_frame`: a decision with no hypothesis before it still standing (each ruled out, contradicted or revised). Measured with a harness run (about $0.20).
- (c) Let the detector use an observation as the trigger (doesn't help alone; departs from the spec).

Recommendation: (b), measured before the end-to-end run.

**Q46 (raised at T8). Q20's capture-side change. Decided 2026-12-17: the recommendation.**

- (a) Leave capture as it is (the compiler handles restatements, T6).
- (b) Tighten "same" in the pair checker's prompt, measured: the C6 pair experiment (about $0.01), then a harness run with Q45 and Q46 together (about $0.20).

Recommendation: (b), measured; back to (a) if the extra re-asks cost recovered items.

**Q47 (raised at T8). The simulated sessions in the end-to-end run. Decided 2026-12-17: the recommendation.**

- (a) 5 personas × 2 sessions, coach mode (about $1).
- (b) 5 personas × 5 sessions (about $2.50), T5's size.
- (c) A course through `tutor next` (the C6 case has no links, so one lesson again).

Recommendation: (a).

**Q48 (raised at T8). A turning point whose trigger cue no check is linked to.** Decided 2026-12-17: (a). In both live end-to-end runs, the extractor wrote the second turning point from the `reframe` answer, with a trigger cue from the same answer ("The valve was the point where…"). The observation a novice can ask for (the vibration dropping when the valve was opened) came from a later answer and is linked to the decision, not to that cue. `trigger_mismatch` (a T1 consistency check; the spec asks only for exactly one trigger check per stage) then fails. No edit to the lesson file can fix it, and the tutor needs a trigger check, so the lesson can't be approved. See `reports/t8_2026-12-17.md` §4 and §7.

- (a) Accept the LLM's trigger check at review, as Q30 does for an unknown trigger: when none of a stage's checks is linked to its known trigger cue, the trigger check may be any of the stage's own checks; the compile report flags it, and your review is the guard. This changes a lesson check.
- (b) An author command that adds a relation in capture by hand (for example `capture relate R47 supports R31`), under Merge's checks. This is a new write path, with a new input kind (a schema change).
- (c) A capture step that, after each answer, proposes links between the new records and the case's turning-point triggers. This is a new agent step, measured with a harness run (about $0.25).

Recommendation: (a) now; (c) after T8 with the other capture follow-ups.

Result: applied 2026-12-17. The end-to-end lesson passes its structural checks and waits for your review (`reports/t8_2026-12-17.md` §8).

**Q49 (raised at T8). Context released at the stage start that gives the new frame away.** Decided 2026-12-17: (a). In the end-to-end lesson, stage 1 opens with three context records from the capture (R24 a filter bed out, R25 low demand, R26 "P-101 had been throttled back for days"); T6's rule releases a later system context at the start of its stage. In 7 of the 10 sessions the novice's first idea was already low flow, so the turning point was tested in only 3. In the account the expert learned these on looking at the flow meter (the same answer as the flow reading). See `reports/t8_2026-12-17.md` §9 and §10.

- (a) Edit this lesson: R24–R26 go with the pump flow check (its result names them), nothing is released at the stage start, and 10 new sessions run (about $0.75).
- (b) As (a), plus a compiler rule: a later system-context record from the same answer as one of the stage's check observations goes with that check, not to the stage start (an assignment-rule change).
- (c) Leave it; T8 ends with this run.

Recommendation: (a); (b) only if another case shows the same (the T6 and T7 lessons don't).

Result: applied 2026-12-17. In the second set of sessions all 10 novices started from the mechanical frame, and in 9 the frame moved in the turn after the trigger check (`reports/t8_2026-12-17.md` §11).

**Q50–Q56 (raised after T8, 2026-12-17). Decided 2026-12-17: Q50 (a), simulation only; Q51–Q56 the recommendations.** The work after T8; details and options in `reports/post_t8_proposal_2026-12-17.md` §3.

- **Q50.** Will real people use the system before the deadline: (a) simulation only, (b) a small pilot with a real expert and a few real novices, (c) real expert material with simulated novices. Your research design; no recommendation.
- **Q51.** The follow-up loop, where the novices' "not recorded" requests become capture questions: (a) a `novice_requests` input kind and a ninth gap rule, `novice_request` (both on the protected list), (b) an interview guide only, (c) leave it. Recommendation: (a).
- **Q52.** The frame classifier's tier: (a) replay T8's logged classifier calls on the cheap tier (≈ $0.10) and decide on the results, (b) keep the strong tier. Recommendation: (a).
- **Q53.** A second field, end to end: (a) a synthetic aerospace maintenance case, (b) a field outside mechanical systems, (c) skip. Recommendation: (a), unless Q50 brings real material.
- **Q54.** Repeat runs: (a) two more C6 harness runs and one more session set on lesson v2 (≈ $1.40), (b) as (a), plus a second full end-to-end run, (c) none. Recommendation: (a).
- **Q55.** Q48 (c) and Q49 (b): (a) a reviewer flag for the Q49 pattern only, (b) Q49 (b)'s compiler rule now, (c) both. Recommendation: (a).
- **Q56.** A code freeze: (a) 2027-02-28, (b) 2027-03-31. Recommendation: (a).

**Q57 (raised at P3, 2026-12-18). The frame classifier's tier.** Decided 2026-12-18: (a), keep the strong tier. Replaying T8's 257 classifier calls on the cheap tier gave the same turning-point outcome in 18 of 20 sessions. In the other 2, a hedged operating-condition answer to the survival question counts as an acceptable alternative frame on the strong tier and as `other` on the cheap tier, so reached unprompted becomes missed. A session set would cost about $0.15 instead of about $0.85. See `reports/p3_2026-12-18.md` §6.

- (a) Keep the strong tier: the outcome stays measured as at T5–T8.
- (b) Move it to the cheap tier: cheaper sets, a stricter measure of alternative frames; earlier runs would be relabelled with the replay script to compare.
- (c) First replay the same calls on the strong tier (≈ $1.50), to see how often it disagrees with itself, then decide.

Recommendation: (a). The strong tier's agreement with itself (c) could also run in P6, as the instrument's test–retest reliability.

**Q58 (raised at P4, 2026-12-18). A decision added before the trigger cue ends the stage's checks. Decided 2026-12-18: (a).** The follow-up round's bearing answer added a decision ("did not order a bearing change", R80). It was placed after the laser alignment check, before the trigger cue R31. The assignment rule "observation after its stage's decision → held back" counts any decision in the stage. So the recompiled lesson v3 lost the flow, alarm and valve checks, and its trigger check became the laser alignment check. See `reports/p4_2026-12-18.md` §3 and §5.

- (a) Narrow the rule: only a decision at or after the stage's trigger cue (when known) holds back later observations; a decision before it belongs to the investigation in the old frame. Recompile v3 (≈ $0.03, with an `e2e follow-up --recompile` step), then review it with T8's edits on your word. A dry run of the assignment gives T8's checks plus the two bearing checks.
- (b) Keep the rule and repair v3 by hand in the review.
- (c) Keep the rule and run set 3 on v3 as compiled.

Recommendation: (a).

Raised 2026-12-18 after your own session on v3 (see the progress line); decided 2026-12-18: the recommendations.

**Q59. How should the tutor answer a question about a concept (like "what is broad-band noise?")? Decided: (a).**
- (a) Explain it from general engineering knowledge: a short definition, labelled as general knowledge, naming no causes and not diagnosing the case, through the leak check. Questions that ask for the case's answer are still turned back, and a question is never swallowed by a hint.
- (b) Acknowledge it but still turn it back.
- (c) Answer only from the case: a definition only if the expert's records hold one, otherwise "not recorded".

Recommendation: (a). Risk: a definition can point toward the answer; the "no causes" rule and the leak check keep it small, and the simulated sessions measure it.

**Q60. What should the workbench be built with? Decided: Streamlit,** a Python library for small browser apps (the alternative: a hand-built page with a small server).

**Q61. Which documents can be uploaded on the Capture page? Decided: text, Markdown, PDF and Word** (text extracted; images and table layout lost). The alternative: text and Markdown only.

**Q62. Must a lesson be approved before you can chat with it? Decided: an Approve button** (runs the structural checks) **and a "try before approving" switch;** sessions on an unapproved lesson are marked in the database and kept out of the thesis numbers. The alternative: approval required every time.

**Q63. Your `p4_capture.db` can't take new material for the pump case. How should it be rebuilt? Decided 2026-12-18: (a) (raised at U2).** It was restored from the p4 snapshot with the offline test embedder, and new records are embedded with the real model; the two can't be compared, so ingest, answer and round refuse the case. (a) A `capture restore-export <export.json> --db <new.db>` command that writes the snapshot's rows as they were, with real embeddings (an exception to "only Merge writes the capture database": it restores what Merge wrote, adds nothing). (b) A one-off rebuild with the test helper and the real embedder, nothing committed. (c) Leave it: add new material as a new case. Recommended: (a). Built the same day: `capture restore-export`, see "Added after U2".

**Q64. P5's lesson review (gear_412_e2e v1). Decided 2026-12-18: (b), approve as compiled (raised at P5).** You want the agents kept general, with nothing hand-fitted to a case. (a) Apply E1 (a "PSEU fault history" check on R36 with R37–R38, available from the stage start; placement had put the history after the trigger, so it was held back) and E2 (rename the trigger check "Post-swap maintenance message" to "Left–right downlock sensor swap", with the survival question and hint 3), approve, and run the 10 sessions. (b) Approve as it is. (c) Other edits. Recommended: (a). Details: `reports/p5_2026-12-18.md` §3.

**Q65. P5's answer key: H1, H7 and H8 bundle two or three facts each. Open (raised at P5).** The extractor writes one fact per record, so a full answer can't reach the threshold. (a) Make each key its main fact, re-score the run from its database (embeddings only) and note the change in the key, as with the pump's H10 after C6 run 1. (b) Keep the keys and give the hand count next to the score. Recommended: (a).

**Q66. A P4 follow-up round on P5's run? Open (raised at P5).** (a) `e2e follow-up` on the run: the 24 "not recorded" requests as `novice_request` gaps, one follow-up round, recovery before and after, the lesson recompiled as v2 and stopped for your review (≈ $0.15; a second session set after review ≈ $1.20, a separate go-ahead). (b) Stop P5 and go on to P6. Recommended: (a): 17 of the requests ask for the hidden reframe that the gap rules missed.

## 10. Smaller choices I made (say if you want any changed)

- **IDs:** `R`/`I`/`G`/`Q` + number, global across cases. Novice records use `N` + number.
- **Status:** current status comes from the append-only `status_events` table, because record rows are immutable.
- **Summarizer:** the capture summarizer cites record IDs inline, which lets the extractor link to existing records.
- **Specialist proposals:** stored as inputs of kind `agent_proposal`, so every record has a real `input_id`.
- **Stray `raw_value`:** a non-`"n/a"` value on a non-observation is coerced to `"n/a"` and logged, not rejected.
- **Closed gaps:** a gap whose rule stops firing after new input is set to `answered`, with the reason "resolved by input I<n>".
- **Case similarity** (for the case linker): embedding of the latest case summary.
- **Repo hygiene:** databases are gitignored and reports are committed. Prompt versions are tracked by git plus the hash in `llm_calls`.
- **Public repo:** the repo is public. Before real expert material or databases go in, consider making it private.

Added while building C1:
- **Blank tags:** a blank entry in `context_tags` counts as a blank field, so the record is rejected.
- **Case of defaults:** values like "Unknown" or "None" are normalized to the lower-case defaults.
- **Unresolved trigger:** a turning point whose `trigger` doesn't resolve to a cue in the same case is kept, with the trigger set to "unknown" and the reason logged. C4 will reject such proposals from the turning-point detector outright.
- **Automatic `triggered` relation:** Merge adds a `triggered` relation from the cue to the turning point.
- **`revises`:** both records are kept and the old record's status becomes `revised`. A `revises` link also explains a high similarity, so that pair isn't marked disputed.
- **Batch order:** when several records from one answer go next to the same target, they keep their order from the answer.
- **Database checks:** besides the append-only triggers, the database itself refuses blank text fields, so a blank can't get in even through a bug.

Added while building C4:
- **Proposals table:** every specialist proposal is stored with the LLM call that made it, whether it was accepted or rejected, and why. Vague-record flags have their own table, with the round.
- **Detector turning points:** a trigger that isn't a cue in the case (or a cue's temp_id in the same batch) rejects the proposal, as planned at C1. A blank rationale also rejects it. The detector isn't called when the case has no cue, since nothing could be a trigger.
- **Questions:** a gap becomes `asked` when its question is stored. One question per gap per round. Ranks follow the writer's order after the checks, and a question cut by a limit leaves its gap open.
- **Question priority:** the question writer's prompt puts cue, turning-point and testing questions before timing and confidence. This is prompt guidance; code only enforces the limits.
- **Vague-record flags:** the record must be in the case; one flag per record per round.
- **Links:** a link goes from this case's turning point to the other case's, with the reason as the relation note. The target must be in one of the cases the linker was shown, which is stricter than "another case" and catches made-up IDs that happen to exist. An existing link isn't added again.
- **Costs:** `cost_report` can count only calls after a given call ID, so a report can price one run on a reused database.

Added while building C5:
- **Round order:** a new round runs the turning-point detector, then the gap rules, then the question writer, so inferred turning points get confirmation questions in the same round. The rules also re-run after every ingest and answer.
- **Waiting questions:** `capture questions` shows the questions still waiting for an answer and writes a new round only when none are left, or with `--new-round`. A question whose gap was closed by other input no longer counts as waiting.
- **Answered means answered:** the gap of an answered question is set to `answered` even when the answer adds no records ("I don't recall"), so it's never asked again.
- **What the extractor gets for an answer:** the question, why it was asked (the gap's description) and the gap's records. For a needs_confirmation question, also which record IDs to give a verdict on.
- **Confirmations (Q3):** checked by Merge. Only an answer to a needs_confirmation question can confirm, and only the records that question asked about, while they're still needs_confirmation; one verdict per record. `corrected` needs a record from the same answer that `revises` the old one. Verdicts that fail a check are dropped and logged.
- **"Confirmed by expert"** is derived from the status history (a status event whose reason starts "confirmed by expert"). It shows wherever records are rendered: show, the summarizer and the specialists.
- **Trace:** Merge stores the IDs of the LLM calls behind each record (every attempt) in its "created" log entry. For older records, trace finds the call by input, temp_id and content.
- **Free-text times:** timeline_gap compares only ISO times, as agreed in Q5. C3 had compared identical free text by mistake.
- **Vague-record flags:** a record is flagged once; a repeat in a later round is dropped and logged.

Added while building C6:
- **Interview index:** each scripted passage has `asked_as` lines, which are generic questions it answers. A passage's score is its best similarity to its text or to one of those lines. Without them, passage-text matching mismatched 6 of 12 calibration questions. The lines were written with the scenario, before any question-writer output, and were not tuned to it afterwards.
- **Thresholds** (`capture.yaml` → `harness`):
  - **0.55 expert match.** Off-topic questions scored 0.30–0.62 and on-topic ones mostly above 0.6.
  - **0.65 recovery.** A record's own paraphrases of an item scored 0.68–0.97, and other items' phrasings at most 0.57 within the fitting types.
- **What counts as recovered:** only records added by the question loop (answers and specialist proposals) of a fitting type. A first-pass record can't count. The best first-pass match is reported, to show the item really was missing.
- **Answer-key corrections are disclosed** in comments in `answer_key.yaml` and in the report (H10's key; `evidence` added to the cue types). Thresholds stayed fixed.
- **Harness calls are logged** as `harness.embeddings` and `harness.passage_selector`, so the cost table separates the instrument from the system. `cost_report` also takes a call-ID range, to price each round.
- **Experiments** for open decisions (`scripts/c6_experiments.py`) read hand-labelled inputs committed under `data/cases/pump_low_flow/experiments/`, labelled before any checker ran. Their agents were under `experiment.*` in `models.yaml` and not wired into either agent. When Q16 was decided, the pair checker became `capture.pair_checker`, and the script now uses that agent.

Added while building C7 (and applying Q16 and Q19):
- **Pair checker scope (Q16):**
  - It runs after Merge for documents, transcripts and answers, not for specialist proposals.
  - Each new, non-disputed record is paired with up to `pair_check.top_k` records from earlier inputs, of any type, at cosine ≥ `pair_check.min_similarity`. Pairs already joined by `revises` or `contradicts` are skipped.
  - A record's pairs are checked most similar first, stopping at the first "same".
  - A failed call changes nothing.
- **Pair-check log:** every verdict goes to `merge_log` (`pair_same`, `pair_contradicts`, `pair_different`, `pair_failed`, `pair_check_dropped`) with the LLM call ID. It doesn't go to the proposals table, because these are Merge's decisions about records, not specialist proposals.
- **Test double:** `FakeBackend` answers `capture.pair_checker` with "different" unless a test scripts it. Tests that don't care about the checker don't need to script it.
- **Retrieval is a class:** the spec's functions are methods of `CaptureReader(path, embedder=None)`, which holds the read-only connection. Results are frozen views defined in `retrieval.py`, not the store's classes. The vocabulary enums are re-exported, so the tutor imports one module.
- **Extra record fields:** `status_reason`, `confirmed_by_expert` and `referenced_by` (incoming relations). With these the tutor can say why a record is disputed, and see what supports a hypothesis, without another query.
- **`has_turning_points`:** counts only active turning points (told by the expert, or confirmed by them). `turning_point_count` counts all of them.
- **Search:** it needs the caller's embedder (the tutor's, which logs to `tutor.db`), and it refuses a store embedded with a different model.
- **Filters:** values are checked against the vocabulary, and an empty list raises, so a typo can't silently return nothing.
- **Test fixture:**
  - Harness run 3's case is committed as a `capture export` (`data/cases/pump_low_flow/captured_run3.json`).
  - `tests/case_fixture.py` restores it row by row, keeping its IDs and statuses, because re-running the agents would give a different case. Records are re-embedded with the test embedder.
  - This is test-only code that writes without Merge. T6 may need the same restore for the compiler.
- **`python -m capture.cli`** now runs the CLI. Before, it printed nothing; only the `capture` script worked.

Added while building T1:
- **Fixture case:** the whole P-101 story as a careful capture would record it, `case_id: pump-p101-ref`.
  - `reference_account.md` merges `first_pass.md` and the full story into one account, with no new facts.
  - `reference_case.yaml` holds its 35 records, extracted by hand.
  - `capture load-case` loads it through `Merge.merge`, input by input, so IDs, placement, relations, `triggered` links and the merge log are made as for extracted input.
  - Anything Merge would change is an error in the file: a rejected or coerced record, a dropped relation, an unresolved trigger, or a near-duplicate.
  - Record IDs are given in order, so the case must go into a fresh database to get R1–R35, the IDs the lesson uses. `check_lesson` catches a mismatch, because a referenced ID must be a record of the lesson's case.
- **Case-file defaults:** omitted fields take the explicit defaults, except `source`. Every record must state its provenance.
- **Sources in the fixture:** plant data, logs and measurements are `documented`; the technician's recollections, senses and reasoning are `expert_testimony`. "Fairly sure, maybe 70 percent" is recorded as confidence `medium`.
- **Two turning points:**
  - Stage 1: the alignment check comes back fine, and misalignment is dropped. The frame after is "unknown, still mechanical".
  - Stage 2: the valve opening leads to the hydraulic reframe.

  The story has one strong reframe, so stage 1 is the weaker turning point.
- **Released text:** neutral data, written by hand. Every record of the case is placed: released, requestable, held back, or in the closing.
- **Lesson schema:** field names as in the spec. Hint levels are the JSON keys "1", "2" and "3". Text fields are never blank. Each file is named `<lesson_id>.json`.
- **Structural checks:** 11 problem codes (`tutor/lesson.py`). The three that T1 names are joined by consistency checks:
  - IDs are unique;
  - item types are right;
  - the rubric trigger is the turning point's trigger, and the trigger check's record is the cue or linked to it;
  - the turning point is held back;
  - nothing is released before its reveal;
  - tags match the record's current values;
  - stages are in timeline order.

  Each code has a broken copy that fails it, and fails nothing else.
- **Key terms:** matched as whole words, ignoring case, with hyphens and spaces treated alike and an optional plural. The check covers everything the novice sees before a reveal:
  - brief and stage-start items;
  - check names, which show in the menu, and check results;
  - hint texts and survival questions.

  Aliases are not checked, since they are never shown.
- **Check results carry no `status`** in the spec's schema, unlike released items. T2's handler will show a result with its record's current status from retrieval, so a disputed record still shows as disputed. This needs no schema change.
- **`tutor lesson check <file or id> [--capture-db]`** runs the checks. It is an addition to the spec's tutor CLI, so a lesson can be checked after editing.
- **`config/tutor.yaml`** has only paths so far (`capture_db`, `tutor_db`, `lessons_dir`). The thresholds come with T2. A path to the capture database lives only in config: the boundary test forbids naming it in `tutor/` code.

Added while building T2:
- **Turn steps:** the session runs, in order:
  1. the request handler matches each check query;
  2. learner merge writes the classifier's changes (`TurnFacts`);
  3. the policy decides (`Decision`), reading only the state, the facts and the ledger;
  4. learner merge writes the decision;
  5. the gate builds the context.

  Learner merge is the only writer of novice records and learner state. The ledger decides what opens and closes. Turn 0 is the session start (the brief), and novice message n is turn n.
- **Classifier output checks:**
  - `check_query` is set only on a check request.
  - `stance` is supports or contradicts on cited evidence, and "n/a" otherwise (Q9).
  - Revise and drop need a target.
  - A target must be a hypothesis of this session. Any other target is rejected and logged, and the record is kept without the relation.
  - Released IDs the novice hasn't been shown are dropped and logged. The ones kept are stored on the record (Q10).
- **Productive turn:**
  - Any of: a new hypothesis, a revision, a drop (a drop counts as a revision), a check request, or a released item cited for the first time.
  - Counted only in the investigate phase. Off-task turns don't count, and aren't investigate turns.
  - Every hint resets the unproductive count, not only P14's. Otherwise a help request followed by one unproductive turn would climb two levels.
- **P12** fires when the frame is committed and the phase is still frame. The table says "committed this turn". The two are the same in normal play, but this way an off-task turn that also commits can't leave the phase stuck at frame.
- **P09** sends the next stage's brief itself, so there is one decision per turn. The brief carries the stage's start items and **the names of the checks new in this stage**, which are added to the menu (Q12). The plan said later stages get only `released_at_start`. Without the names, the novice wouldn't know the new checks exist.
- **Hint level 3** releases the trigger check: its moves are `hint` and then `survival_prompt`. The mock lesson's level-3 hints said "Ask for …". They now say "Look at …", since the result comes with the hint.
- **Q11 (held requests):** every request made before the first commit is held, whatever the handler replied. The commit releases all of them. If the trigger check is among them, P03 fires.
- **Several requests in one turn:** one reply move covers them. It is `check_result` if any reply is a result, else `check_menu`, else `not_recorded`. Every reply is in the move's parameters, including "not available at this point" (Q12).
- **Handler:**
  - Exact name or alias comes first, ignoring case, punctuation and hyphens. Then embedding similarity, using each check's best similarity over its name and aliases.
  - Exact or embedding matches on a later stage's check give "not available" (Q12).
  - The check texts are embedded once per session.
  - "Not recorded" is written as a `check_result` record that answers the request. A released result's record takes the check's confidence.
- **Ledger readings** (`tutor/ledger.py`):
  - **Check requests:** a request answered with a menu, or with "not available", stays open until a result for one of its candidate checks is released.
  - **Predictions:** a prediction is linked to a result when it was made in the same turn as the request, or tests the same hypothesis.
  - **Revisions:** revising a hypothesis closes its untested item and the contradictions on it.
  - **Drops:** dropping a hypothesis closes its untested item and the predictions that test it.
  - **Deflected questions** close at the stage's reveal.
  - **Contradictions** close when the novice revises the hypothesis. The spec's "explains it" has no signal in the classifier output.
- **Contradiction:** a new record that `supports` or `tests` a hypothesis that is dropped or revised. Revising a dropped hypothesis is allowed, as taking it up again. Its status stays dropped.
- **TP outcome:** the hint level that counts is the one on the first reframing turn (Q8). The outcome is stored in `tp_outcomes`, with the levels at that turn and at the reveal.
- **Gate:**
  - The reveal takes the frames from the turning-point record, through retrieval, not from the lesson's rubric. The rubric's only text in any context is the survival question, which the novice is meant to see.
  - **The expert's check sequence** is the lesson's checks whose records fall after the previous turning point and up to this one, in timeline order. The last stage also lists the checks made after its turning point.
  - Records are shown without their relations, which name records the novice may not have seen.
  - Statuses come from retrieval for released items as well as for checks.
  - The `close` move shows the closing records.
- **Support:** each session has a starting hint level and a `probes_before_hint` count. Both default to the config values; fading (T7) will set them from the learner's history.
- **Modes:** T2 builds coach mode. Assessment and modeling came with T4 (below).
- **Tutor replies** are stored from T3, when the responder exists. Until then, the memory view's raw turns hold the novice's messages only.

Added while building T3:
- **Agents** (all through `core/llm.py`: strict JSON schema, Pydantic, one retry with the problems appended, every attempt in tutor.db's `llm_calls` with the session, turn and stage):
  - `tutor.frame_classifier` (strong) → `ClassifierOutput`;
  - `tutor.session_summarizer` (cheap) → `{summary, cited_record_ids}`;
  - `tutor.responder` (cheap) → `{message}`;
  - `tutor.leak_judge` (cheap, off by default) → `{reveals, explanation}`.
- **Classifier context**, beyond the spec's list (message, released items, memory view, rubric):
  - the phase;
  - the tutor's last message;
  - every hypothesis with its status;
  - the trigger cue's text, and whether the novice has seen it.

  The novice has already seen or said all of these, except the rubric, which the spec gives the classifier anyway. Targets and released IDs are not validated in the classifier: learner merge rejects bad ones and keeps the rest of the output.
- **Commitments:** after the first live run, the prompt says a commitment needs explicit committing words, or a clear yes when asked. A hedged guess is a hypothesis only. Without this the trigger result came out before any commitment.
- **Classifier leak check:** `check_query` is checked as well as `content`, since it is echoed into the responder's context. A field that leaks becomes the novice's exact message.
- **Classifier failure:** after its retry, the step raises `ClassifierFailed` before anything is written (the `llm_calls` rows stay). The turn doesn't happen and isn't counted. T4's CLI will ask the novice to send the message again.
- **Summarizer:**
  - It runs after the policy decision, so the responder's summary includes the current turn. The policy never reads the summary.
  - Input: the previous summary, the novice records it hasn't seen, and the status changes since (a drop adds no record).
  - Cited IDs, in the list or inline as `[N12]`, must be this session's novice records. Only the upper word limit is enforced (×1.2).
  - A failed run writes no version, so its records go to the next run.
- **Leak checker:**
  - **Targets:** held-back records of stages not yet revealed, each whole and sentence by sentence, plus each turning point's frame before, frame after and behaviour change. Also the key terms, as whole words or phrases.
  - **Allowed texts:** every message so far, the released items and results, the current hint and, for a responder draft, the gate context itself.
  - **Exemptions:** a key term is exempt when it appears in an allowed text. A sentence is exempt when it is at least `leak_threshold` similar to an allowed sentence.
  - **Logging:** every record over the threshold is logged, not only the best match.
- **Responder:**
  - The regeneration note quotes the draft's blocked sentences and the key terms it used, never the held-back text.
  - The template is generic (no domain words), built from the move's parameters and the hint text. It is leak-checked and logged too.
  - "One question at a time" is in the prompt but not enforced, because the mock lesson's level-2 hints and stage-2 survival question hold two questions each. T6's compiler should write one-question texts.
- **Transactions:** LLM and embedding calls run outside the turn's transaction, because their logging commits. The embedding cache refuses to write inside an open transaction.
- **Gate:** `released_texts`, `hint_text` and `expert_sequence` are now public, for the leak checker and the templates. The context it builds is unchanged.
- **Sessions** started without an LLM client work exactly as in T2: scripted classifier outputs, no replies.

Added while building T4:
- **Mode rows.** Assessment and modeling run the coach table, first match wins, and log the ID of the row that matched. Each mode maps the row to its own action, and no rule IDs were added.
  - **Assessment:**
    - P04 still holds the request (Q11), but replies with `ack`.
    - P06, P13–P17 → `ack`, with no state change (no hint, no deflection).
    - P12 → `ack`, phase → investigate.
    - P07 scores the turning point at the end of the stage and moves to the next stage's `brief`. After the last stage, one turn gives a `reveal` per stage plus the `close`.
  - **Modeling:** every turn advances one `model_step`: P02 for "go on" (the classifier labels it off task), P16 for a question (answered from what has been shown), P05 for check requests, P17 otherwise. After the last step comes the close, then P00.
- **Hint level:** both modes start at hint level 0, whatever the support says.
- **Assessment scoring:** the `tp_outcomes` row is written when the stage ends (`reveal_turn` = that turn). `revealed_stages` is set once, at the combined reveal.
- **Modeling plan** (`tutor/modeling.py`): the lesson's records in timeline order, without the brief and the closing.
  - A step ends after an action, decision, cue or turning point. The mock case has 8 steps.
  - A step belongs to the stage whose stretch holds its first record.
  - The position is the first step not fully in `released_ids`, so there is no new state field.
- **Modeling check requests:** a check a step has shown gets its result. One not yet shown gets "not available at this point", logged in `early_requests`. A step that shows a check closes pending requests for it in the ledger.
- **Leak checker:** takes the released IDs as well. A held-back record already shown by a step stops being a target.
- **Gate:**
  - a Mode section at the top of the context in assessment and modeling;
  - `model_step` shows the step's records, with an instruction to annotate only with what they say;
  - `ack` tells the responder not to coach;
  - the combined reveal labels its parts.

  The responder prompt says to follow the Mode section, and to refer to people as the records do, without guessing gender.
- **CLI:**
  - `tutor run` refuses unreviewed lessons without `--allow-unreviewed`, and always refuses lessons that fail their structural checks.
  - On `ClassifierFailed` it asks the novice to send the message again.
  - `/quit` and the end of input leave the session open.
  - At the end it prints the session's LLM cost.
  - `tutor state` prints the learner state, memory view, ledger, records and turning-point outcomes.
  - `tutor trace` prints per turn:
    - the classifier output;
    - the records and merge log;
    - merge's and the decision's state changes;
    - the handler's replies;
    - the rule and moves;
    - the summary;
    - the gate context's size;
    - the leak checks;
    - the reply.

    `--turn` limits it to one turn; `--context` adds the full gate context.

Added while building T5:
- **Q25 (A01):** see the assessment-mode bullet in §6. The ack carries `time_up`; the gate and the template have a "time is up, the case moves on" line. `PolicyInput.stage_start_turn` is the turn of the last stage change (from `learner_state_log`), and `turns_in_stage` is logged in the decision's inputs.
- **Simulated novices** (`tutor/sim.py`):
  - `tutor.sim_novice` (cheap tier) sees only its persona and the conversation so far, never lesson or capture data.
  - Each message goes through `TutorSession.step`.
  - A classifier failure resends the message once.
  - Stop reasons: ended | max_turns | sim_failed | classifier_failed.
  - One `sim_runs` row per run. Runs in one database are sequential; parallel runs use separate databases.
- **Personas** (`prompts/tutor/sim_personas.md`): reasonable, anchored, answer_seeker, passive; domain-free.
  - After pilot 1, answer_seeker and passive were made more pronounced, because they talked like the reasonable novice.
  - The novice prompt lets a persona ask for shorter messages.
- **Report** (`tutor/sim_report.py`, `tutor sim-report`):
  - The learner state at any turn is rebuilt from `learner_state_log`.
  - A draft is an `llm` or `regenerated` responder attempt; the leak rate is blocked drafts / drafts.
  - A stage's hint level is the highest before the reveal. "Level-1 turns" are turns at level 1 before the trigger was seen.
  - It lists every embedding-matched request, for checking false matches.
  - `--audit` runs the leak judge over every LLM reply sent while something was held back. Its calls are tagged `"audit": true` and reused on a second audit.
- **Leak checker:**
  - Key terms now match as in `lesson.key_terms_in` (hyphens and spaces alike, plural "s"/"es").
  - Nothing is checked once every held-back record is revealed. Before this, a term variant blocked drafts at the last reveal although nothing was left to leak.
- **CLI:** `tutor sim` (persona or all; runs numbered on per persona; `--quiet`; prints the cost) and `tutor sim-report` (several `--tutor-db`, `--audit`, `--out`).

Added after T5 (decisions of 2026-12-16, applied before T6):
- **Q22 (P15 repeats):** `PolicyInput.investigate_turns_at_last_hint` is read from `learner_state_log` (the investigate-turn count at the stage's last hint-level change, 0 if none). The decision's inputs log `investigate_turns_since_hint`.
- **Q26 (results go out with the phase move):** P07, P09 and P10 are one helper, `_after_trigger`. P05 in survival or reflect calls it, and prepends its reply moves when one of them matches.
- **Q23 (request matcher):**
  - `tutor/request_matcher.py`, prompt `prompts/tutor/request_matcher.md`, cheap tier.
  - The matcher sees each candidate's ID, name and aliases, never a result.
  - The handler takes the matcher from the session (only when the session has an LLM client) and calls it before the turn's transaction.
  - `matched_by` is `llm` for its replies, including its "not recorded".
  - The T5 report's "Requests matched by embedding" section is now "Requests matched without an exact name", with a `by` column.
- **Q27 (b):** the classifier prompt line only; no code change.

Added while building T6:
- **Lesson schema (Q29):** `excluded` and `more_source_record_ids` default to empty, and `save_lesson` leaves fields at their default out of the file, so earlier lessons keep their shape. `Lesson.placements()` gives each record's place (for the compiler's tests and `lesson diff`).
- **Checks (Q29, Q30):** `unassigned_record`, `excluded_used`, `trigger_position`; an excluded record listed twice is a `duplicate_id`. For an unknown trigger, the rubric trigger may be a cue, observation or evidence record between the previous turning point and its own.
- **Assignment (`tutor/assignment.py`):** the approved rules, in code only. Links count both ways. An action that is itself excluded never names a check. A grouped check takes its latest member's stage. `problem_formulation` and `assumption` are held back. A brief record with no neutral content is held back in the stage its position falls in.
- **Compiler (`tutor/compiler.py`):** three agents instead of one `tutor.lesson_compiler`, because each agent has one prompt file: `tutor.lesson_compiler_texts`, `tutor.lesson_compiler_terms` and `tutor.lesson_compiler_stage`, all strong tier. Order: texts, then key terms (they must not appear in released text), then one call per stage (hints and the survival question must avoid the key terms).
- **Draft checks:**
  - **Texts:** a raw value must appear in the text as written, ignoring case and runs of spaces, with "→" the same as "->". A check has `compiler.check_aliases_min` to `_max` aliases. No name or alias is used by two checks.
  - **Stages:** hint 3 names the trigger check (its name or an alias), and hints 1 and 2 don't name it. Hints and the survival question use no key term. A given trigger and trigger check must be copied. An unknown trigger must be one of the stage's cue, observation or evidence records before its turning point, and the trigger check one of the stage's own checks.
  - **Key terms:** at most `compiler.key_terms_max`, at most 4 words each.
- **Failures:** a draft that fails twice stops the compile, and nothing is written. A stage without checks stops it too. A lesson that fails a structural check is still written, with the problems in the report, and `lesson approve` refuses it until the file is fixed.
- **Q21 (b) similarity test:** the leak checker's own test, per stage, with nothing exempt. An action that names a check is not counted (it says only that the check was done).
- **Reviewer flags:**
  - records held back for having no neutral content;
  - a proposed trigger (Q30), with the LLM's reason;
  - a frame after with no new explanation (Q27 c);
  - a check whose record comes after its stage's turning point (Q32);
  - dropped key terms;
  - excluded restatements whose pair-checker note says "adds" (Q20). On C6 the code finds nine (R30, R31, R33, R41, R50, R52, R53, R54, R55); the proposal's hand count of six was off.
- **IDs:** brief items are `b1`…, stage-start items `s1-1`…, checks `s<k>-<slug of the name>` (with `-2` on a clash). Tags come from the check's first record.
- **Prompt changes after the first live compile:**
  - Key terms leave out the starting explanation and the ruled-out ones; it had picked "misalignment".
  - Key terms keep the fixes, including the ones the expert only considered.
  - Key terms add no inflections the matcher already covers.
  - Check names are in sentence case.
- **CLI:**
  - `tutor compile --case <id> [--lesson-id] [--capture-db] [--tutor-db] [--force] [--report <file.md>]` prints the cost and the report path relative to the repo.
  - `tutor lesson diff <a> <b> [--capture-db] [--out]`.

Added while building T7:
- **Case set (Q34 a):** `data/cases/t7/case_set.yaml` lists the case files in load order (the reference case first, so it keeps R1–R35), then the links, each with source and target `{case, temp_id}`, type and reason. `capture load-case-set` loads each case through Merge, then adds each link as a similar_to / differs_from relation under one capture input per source case (kind document: the YAML of that case's links) with a `relation_added` merge-log entry. As the case linker would, it refuses a blank reason, an end that is not a turning point, a link within one case and a duplicate.
- **Fixture cases B–E (Q33 a):** each comes with an account file saying it was invented for T7, not captured from an expert. Their lessons were compiled live with `tutor compile` (`reviewed: false`). One hand fix: in `pump_b7_misalignment` I removed the key terms "bearing replacement", "replace the bearing" and "change the bearing". They name the fix for the starting explanation, which the T6 prompt rule leaves out of key terms, and they would have stopped the tutor repeating the novice's own first idea.
- **Fading (Q39, Q40; `tutor/fading.py`):**
  - Computed when a coach session starts: by `tutor run` (unless `--no-fading`, which prints nothing) and by `tutor next`.
  - The window holds finished coach or assessment sessions with at least one turning-point outcome; a session that scored nothing doesn't take a place in it.
  - Assessment and modeling sessions run without fading (the default support), but assessment outcomes count in the window.
  - The support's `basis` names the sessions and counts and is printed with the pick.
- **Starting hint (Q40 1a):**
  - Given once per stage, with the move that leaves the frame phase. After P12 the hint comes before the probe; after P05 it comes after the check results.
  - The hint level does not change.
  - The gate's "Current hint" section, and the leak checker's allowed texts, hold no hint in the brief and frame phases. Before this, a starting level would have put the hint in the responder's context before the commit.
- **Data hints (Q40 2):** the stage's earliest non-trigger check not yet shown, in timeline order (its record's sequence), not counting a result released in the same turn. Any level-1 hint releases one when `data_hints` is on.
- **Independent tier (Q40 3, 4):**
  - Its probes are open: the responder is told not to point at any item, check or part of the system. The template reads "Where are you going with this?".
  - The explain-your-reasoning line is in every stage brief of a coach session.
- **Stage ranges (Q36 a):**
  - At a later start stage, P01 sends a `recap` move first, then the brief with the menu of all available checks. The recap holds the lesson brief, the earlier stages' start items and held-back records, and the earlier checks' results that the learner saw in earlier sessions of the lesson, in timeline order. The other earlier checks stay on the menu (Q36 a: "which the learner saw on the first visit"; the first build recapped all of them, see the T7 report). The earlier stages count as revealed and are not scored.
  - When the range stops early, P09 gives a partial close with no closing records: "We'll come back to this case later." Assessment's combined reveal covers only the range's stages.
  - Modeling mode refuses a range. An end stage equal to the last stage is stored as none.
- **Cross-case question (Q37 a):** a fixed sentence in `tutor/gate.py`, used by both the responder (told to ask it as written and not to say which earlier case) and the templates.
- **Sequencer (`tutor/sequencer.py`):**
  - Concepts are the pool's cases joined by in-pool links in either direction.
  - Anchor ties are broken by: a later stage in its lesson first (so the return step can happen), then the most links, then pool order, then stage order.
  - The similar_to step takes the case whose context tags (over its whole timeline) overlap least with the anchor case's (Jaccard).
  - A step is done when a finished session scored its turning point (anchor, return) or any turning point of its case (the other steps). An unfinished pick is picked again.
  - Remedial candidates: not yet done; outside every concept's plan first, then the most shared tags, then pool order. Picks are recorded in `sequencer_picks`.
- **`tutor next --learner <id> [--course] [--mode coach|assessment] [--dry-run] [--allow-unreviewed]`:**
  - `--dry-run` prints the course's concepts, anchors, plans and notes, then the pick.
  - Modeling mode is refused.
  - Unreviewed lessons are refused, as in `tutor run`.
- **`tutor state`** also shows the support tier and flags, the stage range and the cross-case question.
- **Multi-session sims (Q41 b):**
  - `tutor sim-course [--persona] [--learners] [--first] [--no-memory] [--max-sessions] [--max-turns] [--allow-unreviewed] [--quiet]` runs learner `sim7-<persona>-<n>` through the course, one sequencer pick per session.
  - Memory is the tutor's reveal messages from the learner's earlier sessions, as "Earlier case n:". It goes into a new `{{memory}}` section of `prompts/tutor/sim_novice.md`, with a "nothing yet" line for the first case.
  - I ran each simulated learner with its own tutor database so they could run in parallel (a run's cost is an `llm_calls` ID range).
  - `tutor sim-course-report --tutor-db … [--out]` writes the report. T5's `run_metrics` marks stages outside a session's range `not_in_range`.

Added after T7 (Q42 b, Q43 b; 2026-12-17):
- **Outcome requests (Q43 b):**
  - The request matcher also gets the lesson's closing outcomes, as `- <record ID>: <text>` under "Outcomes (shown only at the end of the case)", since outcomes have no names. They are always all listed, after the top `request_matcher_candidates` checks.
  - An outcome pick is "not available at this point" (the move that carries such replies is still `not_recorded`, Q12) and an `early_requests` row with the outcome's record ID as `check_id` and `close` as `available_in_stage`. It is never part of a menu. This holds in every stage, and in a range that stops early (its partial close shows no outcomes).
  - Only the LLM matcher matches outcomes. With `request_matcher: embedding`, or when the matcher fails twice, such a request is "not recorded", as before.
  - The close (or anything that releases a closing outcome) closes the open check requests that the outcome answered.
  - The matcher prompt gained three rules, each from a live check: a generic request ("another check or finding", "anything else") matches no outcome either; asking to do a check that no candidate gives, when an outcome says what it found, is asking for that outcome; and when the message asks for several checks, each request matches only its own.
- **The `struggling` persona (Q42 b):** a fifth section in `prompts/tutor/sim_personas.md`, domain-free like the others. `--persona all` now runs five personas.

Added at T8 (Q44 a, Q45 b, Q46 b, Q47 a; 2026-12-17):
- **The eighth gap rule, `missing_frame` (Q45 b):** in `capture/supervisor.py`, a decision with no earlier hypothesis still standing when it was made. A hypothesis stops standing once a record earlier than the decision rules it out, contradicts it or revises it, or once its status is `revised`; disputed hypotheses don't count. Answers go before the decision (`answer_placement: missing_frame: before_target`). The question writer's prompt describes it like the other seven.
- **The pair checker's "same" (Q46 b):** "same" now means the new record adds nothing; one that adds a detail (a value, time, duration, condition, reason or result) is "different". Naming the case's equipment, or giving the same time or value another way, is not a detail. `render_for_pair` now shows each record's event time, so a time the earlier record already holds is not taken as new.
- **Compiler fix (found at T8):** a turning point that is a restatement, or that another stage-making turning point revises, no longer makes a stage of its own (`tutor/assignment.py`, `stage_turning_points`). Before, a turning point told twice gave two stages.
- **Q48 (a):** `trigger_mismatch` accepts any of a stage's own checks as the trigger check when the turning point's trigger cue is known but none of the stage's checks is that cue or linked to it (if one is, the trigger check must be linked, as before). The compiler's flag says the reviewer should confirm it. The end-to-end report runs the structural checks on the lesson as it is when the report is written.
- **The compiler's "adds something" flag (found at T8):** it now skips notes that say the record adds *no* detail ("adds no", "adds nothing", "does not add"). The Q46 prompt words most "same" notes that way, and the old pattern flagged them.
- **The end-to-end script (`e2e/`, console script `e2e`):** `e2e run <scenario>`, `e2e resume <run folder>`, `e2e report <run folder>`. A run folder (`data/db/e2e/<scenario>_<time>/`) holds `run.json`, `capture.db`, `tutor.db`, the lesson `<case>_e2e.json`, `capture_report.md`, `compile_report.md` and `capture_export.json`. `run` stops after the compile for your review (Q44 a); `resume` refuses an unreviewed lesson and a lesson failing its structural checks; `--allow-unreviewed` runs straight through and the report says so in its title. Sessions: every persona × 2, coach mode (Q47 a). The combined report (`reports/t8_<date>_e2e.md`) has the capture report, the lesson's stages with the compile flags and checks, T5's session tables, the "not recorded" requests as follow-up questions, and cost per phase. It is written even when the compile fails, and when an `--allow-unreviewed` run stops on a lesson failing its structural checks. `e2e report --out <file>` writes a one-off copy and leaves the run's own report path alone. `e2e resume <run folder> --new-sessions` keeps a finished set of sessions (in `run.json` and `tutor.db`) and runs a new set, with learners of its own (`sim-<persona>-<n>-set2`), after the lesson was edited (Q49); the report covers the newest set and lists every set's cost.

Added after T8 (post-T8 work items, decided 2026-12-17):

- **P1:** `README.md` (a run guide) and `scripts/export_logs.py` (`core/export.py`), which writes one CSV per table of a capture or tutor database. Embeddings are left out, and `llm_calls`' prompts and raw outputs are written only with `--full`.
- **P2, the stage-start flag (Q55 a):** a record released in the brief or at a stage start is flagged for the reviewer when it came from the same *answer* as a check the novice can only ask for later (a check of its own stage or a later one). Documents and transcripts don't count. The compiler adds it to the compile report (`tutor/review.py`, `stage_start_flags`). It is a flag, not an assignment rule.
- **P2, `RecordView.input_kind`:** the retrieval view gives each record's input kind (document, transcript, answer or agent_proposal), read from the inputs table. No database schema changed.
- **P2, `tutor lesson sheet <lesson>`:** a review sheet. It shows the structural checks, the stage-start and late-check flags, and the brief and each stage as the novice and the classifier meet them, with a checklist. It makes no LLM calls.
- **P3, `LLMClient.replay`:** sends logged messages again, unchanged, to the model the agent's config names now; validation, the retry and logging are shared with `call`.
- **P3, `learner_merge.counts_as_reframe`:** the Q8 reframe rule as a function, so the replay uses the session's own rule. The rule is unchanged.
- **P4, the follow-up loop (Q51 a):** `core/handoff.py` defines the novice-requests file (`novice_requests/1`), the only link from the tutor back to capture; both halves import it and neither imports the other. `tutor requests --lesson <lesson> --out <file>` (`tutor/requests.py`) groups a lesson's "not recorded" requests: two request texts are in one group when their embeddings' cosine is at least `request_group_threshold` (0.70, `config/tutor.yaml`), directly or through other texts. Each group keeps its texts, how often each was asked, the sessions and stages, and the closest check with its source record. `capture requests --case <id> --file <file>` stores the file as an input of the new kind `novice_requests` (no records), and the new ninth gap rule `novice_request` opens one gap per group. `capture questions --new-round --requests-only` runs a follow-up round on those gaps only: no turning-point detector, and `accept_questions` rejects a question for any other gap. The question writer's prompt describes the rule.
- **P4, Q58 (a): a stage's decision.** The assignment rule "observation after its stage's decision → held back" now counts only decisions at or after the stage's turning point's trigger cue; with the trigger unknown, any decision of the stage, as before (`tutor/assignment.py`). A decision before the trigger cue belongs to the investigation in the old frame.
- **P4, `e2e follow-up <run folder>`** (`e2e/follow_up.py`): after a finished set, the set's requests go back to the synthetic expert in one follow-up round, recovery is measured before and after, and the lesson is recompiled as the next version (the old file kept as `lesson_v<n>/<lesson>.json`, with `compile_report_v<n>.md` and `lesson_diff_v<a>_v<b>.md`). The set is kept and the review cleared, so the run stops for review; `e2e resume` runs the next set. The combined report's §4 shows each follow-up round and the "not recorded" requests per set, and §5 its cost. `e2e follow-up --recompile [--reason <text>]` compiles the last round's lesson again before any session has run on it (after a compiler change); the replaced lesson, compile report and diff move to `superseded_v<n>_<k>/`. `tutor lesson sheet` now names the compile report next to the lesson file (an end-to-end run's) before the committed ones.
- **P3, `scripts/classifier_replay.py`:** `run` replays a run's frame-classifier calls on another tier into a separate database (the run's database is opened read-only, and the script stops if the prompt changed); `compare` writes the label agreement, the policy facts each label set gives, and the turning-point outcomes.

Added after P4 (U1, from your own session; Q59 a decided 2026-12-18):

- **U1, concept questions (Q59 a):** the classifier has a new change type, `concept_question` (what a term means, or a general fact that doesn't depend on the case); the record written is a `question`. In coach mode the policy puts an `explain_concept` move before whatever the matched row does (not after P00–P02), and P16 deflects only when the turn has a question about the case. The gate tells the responder to answer in one to three sentences from general engineering knowledge, to say it is general background, and to name no cause, reading of the case's data or check; if it can't, to say it is something to work out from the data. The template, used when both drafts are blocked, says it can't go into that without getting ahead of the case.
- **U1, a question on a hint turn:** a question about the case asked on a P13–P15 turn is acknowledged in the hint ("yours to work out from the data") and opens a deflected question in the ledger. Before, the hint replaced it and it was lost.
- **U1, partial check results:** the request matcher also says whether its first pick gives only part of what was asked (`partial`): only for a trend, or readings at other times, of a check named for one reading; not for a comparison the novice wants to make, nor when the check's name covers the change. The gate tells the responder to give the result and, if part of what was asked is neither in it nor already released, to say that part is not recorded; the template says the one result is all the case records for the check. Before, a repeated reading read as "it stayed the same". The matcher's "not a match" list also gained: how a reading changed over a period, where the check is a test of how it responded to an action (a replay matched "vibration over time" to the trigger check).
- **U1, an up-to-date frame:** the summarizer also runs on a turn that states, revises or drops a hypothesis (`summarize_on_frame_change`, before the reply); the memory view puts the current frame first and labels the summary as possibly older; the responder's prompt says the current frame wins and a dropped explanation is never called theirs. A check result given again is marked for the summarizer as the same result, not a new reading. The summaries table accepts the reason `frame_change`; an older `tutor.db` is migrated when it is opened (rows kept, triggers made again).
- **U1, the frame prompt:** `prompt_frame` now spells out each missing part; "commitment" asks the novice to say they hold their explanation for now. In a live replay a bare "commitment" was read as "commit to a check".
- **U1, the classifier prompt changed,** so P3's replay script refuses runs logged before U1 (by design: it stops when the prompt differs).

Added after U1 (U2, the workbench; Q60–Q62 decided 2026-12-18):

- **U2, the workbench (Q60):** `workbench/` and the console script `workbench`. The launcher runs `streamlit run workbench/app.py`, passes `--capture-db`, `--tutor-db` and `--lessons-dir` to the pages, binds to localhost unless given another `--server.address`, and turns off Streamlit's usage statistics and its Deploy button. `workbench/service.py` holds one `Workbench` per browser tab, with one worker thread that makes and uses every database connection, LLM client and tutor session (Streamlit reruns the page in new threads, sqlite refuses a connection from another thread, and a tutor session can't be rebuilt from the database). The pages get plain text and data back. Capture page: ingest, a round of questions (or a P4 follow-up round), answers, the case, gaps and costs. Lesson page: compile (over an existing lesson: the next version, the old file kept as `lesson_v<n>/<lesson>.json` with its report), the review sheet, the compile report and Approve. Tutor page: lesson, learner, mode and fading; the chat; Reset chat (a new session, the old one kept as it is); Details (rule, moves, phase, stage, hint level, the classifier's reading). A message the classifier can't read is noted and changes nothing, as in `tutor run`.
- **U2, documents (Q61):** `capture/documents.py` reads .txt and .md (UTF-8, or UTF-16 with a byte-order mark), .pdf (pypdf: page text; a scanned PDF is refused as having no text) and .docx (python-docx: paragraphs, then table rows). `capture ingest` uses it too; the text it stores is now stripped, with line endings made `\n`. pypdf, python-docx and streamlit are the `ui` extra, which `dev` includes.
- **U2, sessions on unreviewed lessons (Q62):** `sessions.lesson_reviewed` (1, 0, or empty for sessions from before U2), set from the lesson when a session starts, from the CLI, the simulations or the workbench. An older `tutor.db` gets the column when it is opened. `tutor state` and `tutor trace` say "UNREVIEWED lesson" in the header. The reports don't filter on it yet; an analysis can.
- **U2, a case embedded with another model:** `CapturePipeline.check_embedder` refuses ingest, answer and a round of questions for a case whose records were embedded with another model than the one Merge uses, before anything is written (`EmbedderMismatch`; the CLI and the workbench show its message). Before, Merge crashed on vectors of different lengths once the input row was stored.
- **U2, shared result text:** the capture CLI's ingest, round and answer output moved to `capture/views.py` (`ingest_report`, `round_report`, `answer_report`), unchanged, so the workbench shows the same text.

Added after U2 (Q63 a, decided 2026-12-18):

- **Q63 (a), `capture restore-export <export.json> --db <new.db>`** (`capture/restore.py`): puts a `capture export` back into a database that holds no case yet (IDs are global, so a database with any case is refused). Inputs, records, relations, status history, gaps and their history, questions, summaries, vague flags, proposals and the merge log are written with their IDs, and the ID counters continue after them. Records are re-embedded, in one call, from the text Merge embeds, with the configured embedding model. It is the one exception to "only Merge writes the capture database": it writes back what Merge and the specialists wrote and adds nothing. Not restored: `llm_calls` is not in an export, so LLM call IDs point to the original database (`capture trace` says so). A relation whose target is not in the export is skipped and listed. A file that is not an export, or rows that don't fit together, are refused with nothing written. The tests' `case_fixture.load_export` now calls it, so the test cases also get their flags, proposals and merge log.
- **P5, for trying the case yourself:** the gear case's capture export, lesson v1 (not reviewed) and compile report are kept in `data/cases/gear_sensor_fault/p5_e2e/`, as the pump case's are in `p4_e2e/`; the README shows how to rebuild either database with `capture restore-export` and open it in the workbench, and how to start a new system from empty files. `save_lesson` now makes a missing lessons folder (compiling into a new folder failed before).
