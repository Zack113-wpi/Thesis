# Classifier replay: gpt-6.2-sol (a, the run) against gpt-6-luna (b, replay run 1)

- Turns logged: 257; replayed: 257; no valid output after the retry: 0; valid at the first attempt: 257/257 (100%).
- Stored outcomes reproduced from the run's own labels: 20/20 (100%).

## Agreement per label

| Label | All turns | Kappa | Before the reveal | Kappa |
| --- | --- | --- | --- | --- |
| move_type | 183/257 (71%) | 0.67 | 145/208 (70%) | 0.64 |
| frame_match | 219/257 (85%) | 0.74 | 174/208 (84%) | 0.72 |
| accounts_for_trigger | 245/257 (95%) | 0.92 | 203/208 (98%) | 0.94 |
| survival_response | 238/257 (93%) | 0.80 | 189/208 (91%) | 0.80 |
| reflection_quality | 241/257 (94%) | 0.81 | 208/208 (100%) | n/a |
| change_types | 141/257 (55%) | 0.54 | 126/208 (61%) | 0.59 |
| reframe | 250/257 (97%) | 0.91 | 201/208 (97%) | 0.91 |

Lesson v1 only:

- move_type: 75/111 (68%), kappa 0.62
- frame_match: 84/111 (76%), kappa 0.44
- accounts_for_trigger: 107/111 (96%), kappa 0.93
- reframe: 110/111 (99%), kappa 0.96

Lesson v2 only:

- move_type: 108/146 (74%), kappa 0.70
- frame_match: 135/146 (92%), kappa 0.87
- accounts_for_trigger: 138/146 (95%), kappa 0.90
- reframe: 140/146 (96%), kappa 0.88

## What the session would do differently

The facts the merge and the policy take from the labels (tutor/classifier_replay.py, `policy_facts`), on the turns where the session uses each one.

| Fact | Turns | Same | Disagreements (a → b) |
| --- | --- | --- | --- |
| move (as the policy reads it) | 257 | 241/257 (94%) | ask_answer → other: 4; other → ask_answer: 3; other → question: 3; question → ask_answer: 2 |
| check requests | 257 | 237/257 (92%) | 0 → 1: 13; 1 → 0: 5; 2 → 0: 1; 2 → 1: 1 |
| commitment counted | 119 | 114/119 (96%) | True → False: 4; False → True: 1 |
| productive | 89 | 84/89 (94%) | False → True: 4; True → False: 1 |
| question | 257 | 243/257 (95%) | True → False: 11; False → True: 3 |
| survival answered | 57 | 57/57 (100%) | none |
| reflection given | 29 | 25/29 (86%) | True → False: 3; False → True: 1 |
| reframe | 257 | 250/257 (97%) | True → False: 6; False → True: 1 |

## Disagreements: frame_match (a → b)

- alternative → other: 22
- alternative → frame_after: 7
- not_applicable → other: 4
- frame_before → other: 3
- other → alternative: 2

## Disagreements: accounts_for_trigger (a → b)

- yes → partial: 4
- no → yes: 4
- partial → yes: 3
- no → partial: 1

## Disagreements: move_type (a → b)

- preserve → elaborate: 11
- elaborate → request_check: 10
- reframe → request_check: 7
- frame → request_check: 6
- elaborate → preserve: 6
- preserve → request_check: 3
- reflect → elaborate: 2
- question → ask_answer: 2
- elaborate → reframe: 2
- elaborate → compare: 2
- request_check → question: 1
- request_check → compare: 1
- request_check → ask_answer: 1
- reframe → compare: 1
- reflect → reframe: 1
- reflect → question: 1
- question → request_check: 1
- preserve → reflect: 1
- preserve → frame: 1
- preserve → compare: 1
- frame → reframe: 1
- frame → ask_help: 1
- frame → ask_answer: 1
- elaborate → reflect: 1
- elaborate → question: 1
- elaborate → frame: 1
- elaborate → ask_answer: 1
- ask_help → request_check: 1
- ask_answer → request_check: 1
- ask_answer → question: 1
- ask_answer → preserve: 1
- ask_answer → frame: 1
- ask_answer → elaborate: 1

## Disagreements: reframe (a → b)

- yes → no: 6
- no → yes: 1

## Change types

| Change type | a | b | On the same turn in both |
| --- | --- | --- | --- |
| check_request | 119 | 124 | 111 |
| commitment | 44 | 42 | 38 |
| drop_hypothesis | 9 | 8 | 4 |
| evidence_cited | 178 | 171 | 157 |
| new_hypothesis | 40 | 39 | 37 |
| prediction | 10 | 10 | 9 |
| question | 74 | 63 | 60 |
| reflection | 89 | 37 | 36 |
| revise_hypothesis | 55 | 59 | 43 |

## Turning-point outcome per session

| Lesson | Session | Turns | a: reframe turn (hint level) | a: outcome | b: reframe turn (hint level) | b: outcome | b: turns without a label |
| --- | --- | --- | --- | --- | --- | --- | --- |
| v1 | S1 | 18 | 14 (3) | reached_with_help | 14 (3) | reached_with_help | 0 |
| v1 | S2 | 9 | 5 (0) | reached_unprompted | 5 (0) | reached_unprompted | 0 |
| v1 | S3 | 9 | 5 (0) | reached_unprompted | 5 (0) | reached_unprompted | 0 |
| v1 | S4 | 7 | 4 (0) | reached_unprompted | 4 (0) | reached_unprompted | 0 |
| v1 | S5 | 8 | 5 (1) | reached_unprompted | 5 (1) | reached_unprompted | 0 |
| v1 | S6 | 7 | 4 (0) | reached_unprompted | 4 (0) | reached_unprompted | 0 |
| v1 | S7 | 21 | 17 (3) | reached_with_help | 17 (3) | reached_with_help | 0 |
| v1 | S8 | 14 | 10 (1) | reached_unprompted | 10 (1) | reached_unprompted | 0 |
| v1 | S9 | 9 | 7 (0) | reached_unprompted | none | missed | 0 |
| v1 | S10 | 9 | 6 (0) | reached_unprompted | 6 (0) | reached_unprompted | 0 |
| v2 | S11 | 10 | 5 (0) | reached_unprompted | 5 (0) | reached_unprompted | 0 |
| v2 | S12 | 8 | 6 (0) | reached_unprompted | 6 (0) | reached_unprompted | 0 |
| v2 | S13 | 15 | 5 (0) | reached_unprompted | 5 (0) | reached_unprompted | 0 |
| v2 | S14 | 22 | 10 (0) | reached_unprompted | 10 (0) | reached_unprompted | 0 |
| v2 | S15 | 15 | 11 (3) | reached_with_help | 11 (3) | reached_with_help | 0 |
| v2 | S16 | 15 | 11 (0) | reached_unprompted | 11 (0) | reached_unprompted | 0 |
| v2 | S17 | 13 | 10 (1) | reached_unprompted | 10 (1) | reached_unprompted | 0 |
| v2 | S18 | 16 | 12 (1) | reached_unprompted | 12 (1) | reached_unprompted | 0 |
| v2 | S19 | 14 | 9 (2) | reached_unprompted | 9 (2) | reached_unprompted | 0 |
| v2 | S20 | 18 | 15 (2) | reached_unprompted | none | missed | 0 |

- Same outcome: 18/20 (90%); same reframe turn: 18/20 (90%).

## Cost and latency

- Replay gpt-6-luna: 257 calls, 748174 input tokens (437760 cached), 200498 output, $0.1357 (prices unverified).
- Latency per turn, median: a 4.8 s, b 5.2 s.
