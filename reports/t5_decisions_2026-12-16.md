# T5 decisions applied (2026-12-16)

You chose Q22 (b), Q23 (c), Q26 (b) and Q27 (b)+(c). All four are applied except Q27 (c), which is part of T6.

**Tests:**
- 461 offline tests pass, 20 of them new.
- The two tutor live tests pass. One runs five scripted messages through the real classifier; the other loads the fixture with real embeddings and checks the lesson.

## Q22 (b): the hint ladder repeats

P15 now raises the hint level one step whenever `turns_before_ladder` (6) investigate turns have passed since the stage's last hint, or since the stage began. It does this up to level 3, which releases the trigger check.
- Any hint restarts the count, P13 and P14 as well as P15.
- P05 (a check request) still comes before P15. So the repeat fires on the novice's next turn that isn't a check request.
- The decision's inputs log `investigate_turns_since_hint`.

New tests:
- the ladder fires at turns 6, 12 and 18, reaching level 3 and the survival phase;
- a P13 hint restarts the count.

## Q26 (b): check results no longer postpone the reveal or the reflection

| Phase | Before | Now |
| --- | --- | --- |
| Survival, answered and committed, with a check request | P05: the result only | P07: the result, then the `reveal` |
| Reflect, with a check request | P05 | P10: the result, then `reflect_prompt`; or P09 when the reflection is given: the result, then the next stage's `brief` or the `close` |
| Survival, not yet answered and committed | P05 | P05 (unchanged) |
| Assessment, survival passed, with a check request | the stage end, without the result | the result, then the stage end |

The logged rule is the phase's own rule (P07, P09 or P10). Four new tests cover these cases, and template rendering works for the combined moves.

## Q23 (c): the request matcher

A request with no exact name or alias match now goes to `tutor.request_matcher` (cheap tier).
- **What it sees:** the request, the novice's message, and the 3 checks with the highest embedding similarity from every stage. Each check is shown with its ID, name and aliases, never a result.
- **What it returns:** the IDs of the checks asked for, most likely first, or none. Code checks that every ID is a candidate, with one retry.

How the picks become a reply:

| Picks | Reply |
| --- | --- |
| None | "Not recorded", logged to `unmatched_requests` |
| The first pick is available now | Its result |
| The first pick belongs to a later stage | "Not available at this point" |
| Two or more available now | A menu of those (the spec's menu) |

If the call fails twice, the old embedding rule decides. `request_matcher: embedding` in `tutor.yaml` switches the matcher off. Sessions without an LLM client (the scripted tests) keep the embedding rule. There are 13 new tests.

### Live replay on T5's requests

I replayed T5's 164 distinct non-exact requests, each with the novice's message, through the matcher, and compared the replies with my T5 hand labels. The first prompt version was too strict: it read "the alignment check result" as an outcome rather than a check, and lost 23 right matches. This table is for the second version, now in `prompts/tutor/request_matcher.md`.

| T5 reply (hand label) | Requests | Matcher now |
| --- | ---: | --- |
| Embedding match, right | 101 | 94 identical; 3 narrowed (a menu became the right single check); 4 "not recorded" |
| Embedding match, wrong | 59 | 55 "not recorded"; 1 "not available yet" (correct); 3 still a result |
| Embedding match, borderline | 8 | 2 identical; 2 changed; 4 "not recorded" |
| Not recorded | 30 | 27 identical; 3 changed |

- **The 4 right ones lost:**
  - three ask whether the pump's *noise* changes with flow, where the throttle test records *vibration*;
  - one asks for a "safe valve position".
- **The 3 wrong ones still answered:**
  - two compare 110 m³/h with the pump's permitted minimum and get the flow reading again, which the novice already had;
  - "suction conditions while throttled back" gets the plant operating conditions.
- **Not recorded → now matched:**
  - "which valve was used to throttle P-101" is now "not available yet". The T5 report said it should be.
  - "signs of cavitation or unusual hydraulic noise" now gets "Listen to the pump". I think that is right; my T5 label had it as absent.
  - "anything else in the record that confirms low-flow recirculation" gets the flow reading. That is doubtful.

The two prompt versions together made 328 matcher calls, all valid on the first try, for about $0.04. That is about $0.0001 per request.

## Q27 (b): a clear drop can match `frame_after`

I added one line under `frame_match` in the classifier prompt: when the expert's frame after mainly drops the frame before, a clear drop matches `frame_after`; when the frame after names a new explanation, a drop alone stays `not_applicable`. There is no code change and one new test (the line is in the prompt).

### Live replay

I replayed T5's 118 survival-phase classifier calls with the new prompt (same inputs, strong tier):

| `frame_match` in T5 → now | Stage 1 | Stage 2 |
| --- | ---: | ---: |
| not_applicable → frame_after | 11 | 0 |
| alternative → frame_after | 3 | 1 |
| alternative → other | 1 | 1 |
| other → alternative | 1 | 0 |
| Unchanged | 67 | 33 |

- **All 11 stage-1 drop messages** now match `frame_after`. Accounts-for-trigger is still "yes" on 10 of them. The eleventh is passive #5's later "Yes, I commit to dropping it", which was already "no" in T5.
  - These cover the 10 answer_seeker and passive runs that T5 scored "missed".
  - With a reframe at hint level 0, they would now score reached_unprompted.
- **No stage-2 message moved to `frame_after` for a drop alone.** Stage 2's frame after names a new explanation. Passive's "I'd keep the cause open" went to `other`.
- **The other changes** are mostly between `alternative` and `frame_after`, which score the same.
- **`survival_response`** changed on 14 messages, mostly preserve ↔ elaborate. That looks like run-to-run noise: the prompt change doesn't touch it.

Cost: about $1.20.

Q27 (c), flagging turning points whose frame after names no new explanation, is part of T6. The C6 case's only turning point is such a case: its frame after is "Wasn't sure of anything for a while."
