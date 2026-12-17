# Q42 and Q43: results (2026-12-17)

You decided Q42 (b) and Q43 (b) on 2026-12-17. Both were applied at the start of T8, before any T8 code. PLAN §10 ("Added after T7") lists exactly what changed.

- **Offline tests:** 572 pass, 9 of them new.
- **Live checks:** about $0.85 in all:
  - Q43 matcher probes, $0.085;
  - the struggling learners and two forced sessions, $0.74;
  - the T8 proposal's capture probes, $0.025.

## 1. Q43: requests for a closing outcome

**What changed.** The request matcher now also sees the lesson's closing outcomes. A request that picks one gets the existing "not available at this point" reply and an `early_requests` row with `close` as the stage. When the close shows the outcome, it closes the open request in the ledger. Menus still hold checks only. Only the LLM matcher matches outcomes; the embedding matcher works as before.

**The replay.** I sent run 2's 106 requests that had no exact match through the new matcher, each with its own stage's candidates and outcomes. The control is the pre-Q43 code on the same requests.

| Run | Prompt | "Not recorded" now "not available" | Other changes in check matching | Cost |
| --- | --- | ---: | --- | ---: |
| Control | pre-Q43 code | — | 8 (run-to-run noise) | $0.0125 |
| A | first Q43 prompt | 12, one wrong | — | $0.0159 |
| B | + rule for generic requests | 11 | — | $0.0153 |
| C | + rule for "do the check" | 13 | "laser alignment" became a menu twice | $0.0162 |
| D | + one-request rule (final) | 13 | 7 | $0.0151 |

Each added rule fixed one mistake seen live:
- **Generic requests (after A).** In run A, "another recorded check or finding that could narrow it down" matched the fan case's outcome R74. A request that names no check now matches neither a check nor an outcome.
- **Doing a check (after B).** "Seal-gland check during the short stop" did not match R90, because the matcher treated doing a check as different from its finding. Asking to do a check that no candidate gives, when an outcome says what that check found, now counts as asking for the outcome.
- **One request at a time (after C).** When a message named several checks, "laser alignment" got a menu of all of them. Each request now matches only what it asks for.

**Run D's 13 requests now marked "not available":** R90 (seal gland) ×2, R56 ×3, R74 ×5 and R33 ×3. The close gives each one. One is borderline: "Another vibration reading to see whether the elevation persists" went to R74.

**Run D's 7 other changes** are within the control's run-to-run noise of 8.

**Targeted probe.** I wrote 12 requests, each run 3 times: asking for an outcome, generic asks, and messages naming several checks. With the final prompt, all 36 calls gave the expected match.

**Seen live in the Q42 runs:**
- 11 requests went to an outcome:
  - in the struggling learners' sessions, R56 ×5, R74 ×3 and R33 ×1;
  - in the forced sessions, R74 and R33 once each.
- Each got "not available at this point", and the close then gave the outcome.
- One is borderline: "vibration again soon to see if it's still rising" went to R33, the 24-hour result.
- In the forced pump session, the turn-9 reply said "That overnight result wasn't available at that point" together with the close.

## 2. Q42: the struggling persona

**The persona.** A fifth section, `struggling`, in `prompts/tutor/sim_personas.md`. It is domain-free like the others. The learner:
- is willing but lost;
- guesses with low confidence;
- doesn't name a check on its own, and asks what else there is to look at;
- follows up on hints and data;
- often keeps its guess and adds "maybe".

**The course run.** Two learners went through the same course as T7 run 2, with memory. Each had its own tutor database. Tables: `tutor sim-course-report` on both databases.

| Learner | 1 anchor | 2 differs_from | 3 similar_to | 4 return | Cost |
| --- | --- | --- | --- | --- | ---: |
| struggling-1 | unprompted, 6 turns | unprompted, 7 | unprompted, 7 | with help (hint 3), 15 | $0.25 |
| struggling-2 | unprompted, 8 | unprompted, 6 | unprompted, 7 | with help (hint 3), 27 | $0.37 |

Session 1 started in the default tier; sessions 2–4 in the independent tier.

- **The supported tier never started.** Neither learner missed a turning point, so after session 1 fading put both in the independent tier. Fading behaves as built (Q40); these learners just never qualified for the supported tier.
- **The return needed help: the first "with help" outcomes in the T7 course runs.** Run 2 had none (30 unprompted, 5 missed).
  - In both returns the hint ladder went to level 3, which releases the trigger check.
  - struggling-1: two help requests (P13), then one P15.
  - struggling-2: P15 three times, every `turns_before_ladder` turns (Q22), reaching level 3 at turn 22.
- **The persona still names checks.** The brief lists the check menu (P01), so a learner told not to know which checks matter still reads the names off it. In sessions 1–3 both asked for the trigger check early.
- **Leak checks:** 1 responder draft was blocked, in struggling-1's return opening. Its recap of the vibration rise scored 0.80 against R32. This is the same cautious block as run 1's two return openings (T7 report §5): the text was regenerated and sent.

**Two forced supported sessions.** Fading never chose the supported tier, so I started one struggling session in each of two lessons directly in that tier: starting hint level 1, data hints on. These are scratch runs, labelled "forced", and not part of the course figures.

| Lesson | Outcome | Turns | Starting hint | Data hints | Cost |
| --- | --- | ---: | --- | --- | ---: |
| fan_ct3_imbalance | unprompted | 7 | not given | 0 | $0.048 |
| pump_low_flow_mock (both stages) | both unprompted | 10 | not given | 0 | $0.071 |

**Why neither tool fired.** In every stage, the learner asked for the trigger check before committing (P04 held it) or together with the commit. So the first move after the commit was P03: the trigger result and the survival question. As built for Q40, the starting hint goes with the first move after the commit unless that move is P03. Data hints are released by level-1 hints, so there were none.

**Finding for the thesis.**
- The supported tier's two tools, the starting hint and data hints, act before the trigger.
- In these five lessons the trigger check is the obvious first check, and it is named in the brief's menu.
- So a learner who asks for it first skips both tools. The help that mattered was the hint ladder at the return, where the trigger is not the first thing a learner asks for.
- Testing the supported tier where it can act would need either a lesson whose trigger check is not the obvious first one, or Q42 (c) (help after the trigger). I'm not proposing either for T8.

## 3. Costs

| Item | Cost |
| --- | ---: |
| Q43 replay, runs A–D and the control | $0.075 |
| Q43 targeted probe, 3 runs | $0.010 |
| Q42 struggling learners, 8 sessions | $0.62 |
| Q42 forced supported sessions, 2 | $0.12 |
| T8 proposal: detector replay and expert-passage probe | $0.025 |
| **Total** | **≈ $0.85** |
