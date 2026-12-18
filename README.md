# Expertise capture and tutoring: thesis prototype

An exploratory research prototype with two halves:
- **The capture agent** turns an engineering expert's documents and interview answers into a structured case: observations, cues, hypotheses, decisions, turning points and how they relate. It then asks the expert follow-up questions in the style of the Critical Decision Method, to fill the gaps it finds.
- **The tutor agent** coaches a novice through the same investigation, from a lesson compiled out of the captured case. The novice frames the problem, asks for checks and commits to a view before anything of the expert's is shown.

The system is domain-agnostic. Nothing in the code assumes a field of engineering.

**Two rules hold throughout:**
- **LLM agents propose; code validates, decides and writes.** Only Merge writes the capture database. Only the learner-state merge writes the tutor's learner state. Only code decides what the novice sees.
- **Every LLM call is logged** in an `llm_calls` table, with its prompt, output, tokens and latency.

**Where to find what:**
- **The design and every decision:** `PLAN.md` (§9 lists the decisions, Q1 onwards).
- **What each milestone built and measured:** `reports/`.
- **The tutor's read-only view of capture:** `RETRIEVAL.md`.

## Setup

You need Python 3.11 or later.

```bash
pip install -e ".[dev]"
```

```bash
cp .env.example .env
```

- **Your OpenAI key:** put it in `.env` (`OPENAI_API_KEY=...`). `.env` is gitignored; never commit it.
- **Models:** each agent's model is set in `config/models.yaml`, as a tier (strong or cheap) or a block of its own. Any OpenAI-compatible host works there.
  - The prices in that file are unverified estimates, so every cost the tools print is an estimate too.
- **Thresholds and counts:** in `config/capture.yaml` and `config/tutor.yaml`.
- **Prompts:** one file per agent, in `prompts/`.

**Tests:**

```bash
pytest
```

```bash
pytest -m live
```

- The first runs the offline tests: no network, no cost.
- The second runs the 9 live tests. They need the key and cost about $0.35.

## Try it in two minutes

This loads a hand-built case and runs a short tutoring session on its mock lesson, using scratch databases. It costs about a cent.

```bash
capture load-case data/cases/pump_low_flow/reference_case.yaml --db data/db/demo_capture.db
```

```bash
tutor run --lesson pump_low_flow_mock --learner demo1 --allow-unreviewed --capture-db data/db/demo_capture.db --tutor-db data/db/demo_tutor.db
```

- Type one message per line as the novice. `/quit` stops.
- `--allow-unreviewed` is needed because the mock lesson hasn't been approved.
- What to expect: you commit to an explanation before any check result comes back. The tutor turns questions about the case back to you, but explains a term or a general fact ("what is broad-band noise?") from general knowledge, labelled as such. A check that holds only part of what you asked (one reading when you asked for a trend) gives what it has and says the rest is not recorded.

Then look at what happened:

```bash
tutor state --session S1 --tutor-db data/db/demo_tutor.db
```

```bash
tutor trace --session S1 --tutor-db data/db/demo_tutor.db
```

- `state` shows the learner state, the memory view and the open items.
- `trace` shows each turn: the classifier's labels, the records written, the policy rule that fired, the gate's context and the leak checks.

## The workbench (in your browser)

The workbench puts capture, lessons and the tutor on three pages, so you can go back and forth between them. It does what the commands below do, through the same code, and writes to the same databases.

```bash
workbench
```

- It opens at http://localhost:8501 (if no browser opens, go there yourself). Stop it with Ctrl+C in the terminal.
- It needs the `ui` extra, which `pip install -e ".[dev]"` includes. For the workbench alone: `pip install -e ".[ui]"`.
- **Your own files:** the workbench starts with the databases and lessons folder in `config/`. To use others, give them when you start it, or change them under **Files** in the sidebar.
- **Try a finished case:** two cases come with the repository as snapshots (a capture export and its lesson). Rebuild a case's database once (one embedding call, well under a cent), then start the workbench on it:

  | Case | Rebuild its database (once) | Start the workbench on it |
  | --- | --- | --- |
  | Pump P-101 (lesson v3, approved) | `capture restore-export data/cases/pump_low_flow/p4_e2e/capture_export.json --db data/db/pump.db` | `workbench --capture-db data/db/pump.db --tutor-db data/db/my_tutor.db --lessons-dir data/cases/pump_low_flow/p4_e2e` |
  | Aircraft 412 gear fault (P5, lesson v1, not yet approved) | `capture restore-export data/cases/gear_sensor_fault/p5_e2e/capture_export.json --db data/db/gear.db` | `workbench --capture-db data/db/gear.db --tutor-db data/db/my_tutor.db --lessons-dir data/cases/gear_sensor_fault/p5_e2e` |

  The gear lesson isn't approved yet: read it on the **Lesson** page and press **Approve**, or turn on **Try before approving** on the **Tutor** page.
- **Start again with a new system:** nothing about a case lives in the code. The cases, lessons and learners' history are all in the two databases and the lessons folder. Give new names and you start from nothing (the folder is made when the first lesson is compiled):

  ```bash
  workbench --capture-db data/db/new_system.db --tutor-db data/db/new_tutor.db --lessons-dir data/lessons/new_system
  ```

  Deleting a `.db` file clears what it held. Keep the ones you may want back.
- **Capture page:** pick a case or start a new one. **Add text or a document** takes pasted text or a file (.txt, .md, .pdf or .docx; only the text is kept, so a scanned PDF has nothing to give). **Questions for the expert** writes the next round of questions and has a box to answer each one. **Case** and **Gaps** show the timeline, summary and gaps; **Costs** shows what the case's calls cost.
- **Lesson page:** compile a case into a lesson, then read its review sheet and its compile report (the flags and the sentences close to held-back records) and press **Approve**. Compiling over an existing lesson makes the next version and keeps the old file in `lesson_v<n>/`.
- **Tutor page:** pick a lesson, a learner ID and a mode, and start a chat. **Reset chat** starts the lesson again in a new session; the old one stays in the tutor database. **Details** shows what the tutor decided each turn (the rule, the moves, how your message was read). Only approved lessons are listed unless **Try before approving** is on; a session on an unapproved lesson is marked as such in the tutor database.
- **A case embedded with another model can't take new material:** adding to it is refused with a message. The `p4_capture.db` you made earlier with the test helper is one; use the rebuilt `pump.db` above instead.
- It listens on your computer only. Anyone who can open it can spend your API key.

## Capture: from an expert to a case

The capture database is `data/db/capture.db` unless you pass `--db`.

| Step | Command |
| --- | --- |
| 1. Read in the expert's account: a .txt, .md, .pdf or .docx file (`--kind transcript` for an interview) | `capture ingest <file> --case <id> --kind document` |
| 2. Get the questions waiting for the expert, or a new round | `capture questions --case <id>` |
| 3. Record each answer | `capture answer --case <id> --question <qid> "<answer>"` (or `--file <path>`) |
| 4. Repeat 2 and 3 for as many rounds as needed | |
| 5. Look at the case | `capture show --case <id>`; `capture gaps --case <id>` |
| 6. See where a record came from | `capture trace --record R12` |
| 7. Link turning points to other cases | `capture link --case <id>` |
| 8. Export the case as JSON | `capture export --case <id> --out case.json` |
| 9. See what the calls cost | `capture costs --case <id>` |
| 10. Put an exported case back into a new database (same IDs, real embeddings) | `capture restore-export case.json --db <new.db>` |

**Notes:**
- Each answer goes through extraction and Merge, and is placed in the timeline by the record its gap was about. The gap rules then run again.
- **What novices asked for that the case does not record** comes back as a novice-requests file (P4). Make it on the tutor side, add it to the case, then ask about it in a follow-up round:

  ```bash
  tutor requests --lesson <lesson> --tutor-db <tutor.db> --out requests.json
  ```

  ```bash
  capture requests --case <id> --file requests.json
  ```

  ```bash
  capture questions --case <id> --new-round --requests-only
  ```

  `tutor requests` groups similar requests (no LLM calls). `capture requests` opens one `novice_request` gap per group. The round asks about those gaps only; answer them with `capture answer` as usual, then recompile the lesson.
- `capture load-case` and `capture load-case-set` load hand-built cases (YAML) through Merge, for testing. Use a fresh database: record IDs are given in load order.

**The synthetic expert (C6 harness)** answers the question loop from a scripted full story, and measures which hidden items the questions recovered:

```bash
python -m capture.harness data/cases/pump_low_flow --rounds 3 --report reports/my_harness_run.md
```

- A scenario folder holds `first_pass.md`, `full_story.yaml` and `answer_key.yaml`.
- Each run gets a new database under `data/db/harness/` unless you pass `--db`.
- A run of 3 rounds costs about $0.20–0.26.

## Lessons: compile, review, approve

```bash
tutor compile --case <case_id> --report reports/compile_<case>.md
```

- This writes `data/lessons/<lesson_id>.json` with `reviewed: false`, about $0.03 per lesson. The lesson ID is the case ID with every character other than a letter or digit turned into `_`, unless you give `--lesson-id`.
- **The compile report** lists the stages, what is released, requestable or held back, and the flags for the reviewer.

**Review the lesson file.** A review sheet helps:

```bash
tutor lesson sheet <lesson_id> --out reports/review_<lesson_id>.md
```

- **What it lays out:** the structural checks and two code flags, then the brief and each stage as the novice and the classifier meet them, with a checklist.
- **The two flags:** context released together with a later check's answer, and checks that come after the turning point.
- **Cost:** no LLM calls.

Then approve it:

```bash
tutor lesson check <lesson_id>
```

```bash
tutor lesson approve <lesson_id>
```

- **What to look for:** what each stage releases at its start, the check names, and which check is the trigger. Nothing at the start should give the next frame away (see `reports/t8_2026-12-17.md` §9–§11).
- **Approval:** `approve` runs the structural checks and sets `reviewed: true`, refusing a lesson that fails them. The tutor refuses an unreviewed lesson unless `--allow-unreviewed` is given (testing only).
- **Comparing two lessons of a case:** `tutor lesson diff <lesson> <other> --out diff.md`.

## Tutoring sessions

```bash
tutor run --lesson <lesson_id> --learner <id>
```

- **Modes:** `--mode` is `coach` (the default), `model` (a walkthrough of the expert's path) or `assessment`.
- **Support fading:** in coach mode, the starting support fades with the learner's earlier sessions, unless `--no-fading` is given.
- **No resume:** `/quit` leaves the session where it stopped. There is no resume.

`tutor next --learner <id>` asks the case sequencer which lesson comes next for this learner, according to the course file in `config/tutor.yaml`, and then runs that session. `--dry-run` shows the pick without running it.

## Simulated novices

| What | Command |
| --- | --- |
| Personas through one lesson | `tutor sim --lesson <id> --persona all --runs 2 --quiet` |
| A report: leak rate, hint levels, turning-point outcomes, "not recorded" requests, cost | `tutor sim-report --lesson <id> --tutor-db data/db/tutor.db --out reports/sims.md` |
| The same, with the leak judge reading every reply | add `--audit` (it writes judge calls into the database, so run it on a copy) |
| Simulated learners across several sessions, through the sequencer | `tutor sim-course --persona all --learners 1 --quiet` |
| Their report | `tutor sim-course-report --tutor-db data/db/tutor.db --out reports/course.md` |

- **The personas** are in `prompts/tutor/sim_personas.md`: reasonable, anchored, answer_seeker, passive and struggling.
- **Cost:** a session costs about $0.07–0.10, most of it the frame classifier.

## The end-to-end run

This goes from a harness scenario to the combined report.

```bash
e2e run data/cases/pump_low_flow
```

```bash
tutor lesson approve <run folder>/pump_p101_e2e.json --capture-db <run folder>/capture.db
```

```bash
e2e resume <run folder>
```

1. `run` captures the case (3 rounds with the synthetic expert), compiles it and stops for your review.
2. After you review and approve the lesson, `resume` runs the sessions (each persona twice) and writes the combined report.
3. `e2e resume <run folder> --new-sessions` runs a further set of sessions after you edit the lesson, keeping the earlier set.
4. `e2e follow-up <run folder>` sends a finished set's "not recorded" requests back to the synthetic expert in one follow-up round, recompiles the lesson as the next version and stops for your review; `e2e resume <run folder>` then runs a new set on it (P4). The earlier lesson is kept in `lesson_v<n>/` with a diff (`lesson_diff_v<a>_v<b>.md`). The compiler starts from the case, so edits from your last review are not carried over: the diff shows them. `e2e follow-up <run folder> --recompile` compiles that lesson again, as long as no session has run on it. A follow-up round costs about $0.10 up to the review.
5. `e2e report <run folder>` rewrites the report without any LLM calls.

**Cost:** a run with one set of sessions costs about $1.00–1.30.

## Data, logs and analysis

**Where things are kept:**
- **Databases:** under `data/db/` (gitignored). An end-to-end run keeps everything in its own folder, `data/db/e2e/<scenario>_<time>/`.
- **Inputs:** cases, lessons and courses are in `data/`.
- **Reports:** in `reports/`, committed.

**For analysis outside SQLite,** export a database to CSV, one file per table:

```bash
python scripts/export_logs.py data/db/tutor.db exports/tutor
```

- **What it writes:** works for capture and tutor databases alike. `_tables.csv` lists the tables, their row counts and any columns left out.
- **Left out:**
  - embeddings, always;
  - in `llm_calls`, the prompts and raw outputs, unless `--full` is given.
- **Format:** UTF-8, and JSON columns stay JSON text.

**To relabel a run's turns with another model tier,** replay its logged frame-classifier calls with the same inputs, then compare the labels and the turning-point outcomes (P3):

```bash
python scripts/classifier_replay.py run data/db/e2e/<run>/tutor.db data/db/experiments/replay.db --tier cheap
```

```bash
python scripts/classifier_replay.py compare data/db/e2e/<run>/tutor.db data/db/experiments/replay.db reports/<folder>
```

- **`run`:** reads the run's database read-only and logs the replay's calls to the second database. Started again, it skips turns already replayed. It stops if the classifier prompt has changed since the run.
- **`compare`:** writes `summary.md`, `turns.csv` and `sessions.csv`.
- **Cost:** about $0.14 per 257 turns on the cheap tier, or $1.50 on the strong tier.

**The tutor tables most used in analysis:**

| Table | What it holds |
| --- | --- |
| `turns` | the conversation |
| `tp_outcomes` | turning point reached unprompted, with help, or missed, and when |
| `policy_decisions` | each turn's rule and move |
| `leak_checks` | what the gate blocked |
| `unmatched_requests` | the "not recorded" requests |
| `sim_runs` | simulated runs |
| `llm_calls` | tokens, latency and outputs |
