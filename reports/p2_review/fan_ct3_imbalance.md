# Review sheet: fan_ct3_imbalance v1

- Lesson file `data/lessons/fan_ct3_imbalance.json` (NOT reviewed); case `fan-ct3-imbalance`, read from `data/db/t7_capture.db` (17 records).
- 1 stage(s), 2 checks, 5 brief items, 0 records excluded.
- Compile report: `reports/t7_compile_fan_ct3_imbalance.md` (its "For the reviewer" flags, including the LLM's choices and the similarity hits, are not repeated here).

## Checks before approval

**Structural checks:** all pass.

**Released context from the same answer as a later check (P2):** none.

**Checks from after the turning point:** none.

**To check by reading:**
- [ ] Nothing in the brief or at a stage start gives the next frame away (T8 §9: R24–R26).
- [ ] No check name says what changed or names the next frame (T8 §11: "Vibration after valve opening").
- [ ] The trigger check is the observation that changed the expert's mind.
- [ ] A check that comes after the turning point in the case doesn't give the turning point away; hold it back if it does (T8: the throttle test).
- [ ] Result texts are data with no interpretation, and each carries the right source and confidence.
- [ ] The hints climb from general to specific, and none states the expert's frame after.
- [ ] The frame before, frame after and acceptable alternatives are what the classifier should match.

## Brief (shown at the session start)

| Item | Text shown | Record | From |
| --- | --- | --- | --- |
| b1 | CT-3 is one of four induced-draught fans on the cooling tower at the Eastfield chemical plant. | R59 | document I3 |
| b2 | CT-3 has a six-blade, 7 m fan driven through a right-angle gearbox by a 90 kW motor. | R60 | document I3 |
| b3 | In summer, the tower can lose only one fan for a few hours at a time. Fan deck work requires the fan to be stopped and locked out. | R61 | document I3 |
| b4 | Two damaged blades on CT-3 were replaced on 5 June. | R62 | document I3 |
| b5 | The next morning, CT-3 gearbox vibration was recorded as about 2.0 mm/s → 5.5 mm/s (alarm limit 4.5 mm/s). | R63 | document I3 |

## Stage s1

- **Turning point:** R71 (turning_point, document I3): "After the balance check came back within grade, the technician dropped imbalance, stopped looking at the blades and "didn't know what it was for a while"."
- **Frame before:** The technician was about 75 percent sure the two new blades had left the fan out of balance.
- **Trigger:** R70 (cue, document I3): "The balance check came back within grade."
- **Frame after:** Not imbalance; the cause was unknown.
- **Behaviour change:** The technician stopped investigating the blades and turned to the structure and mounting. At the next stop, the technician had the gearbox and motor mounting checked and every base bolt re-torqued.
- **Acceptable alternative frames:** Worn gearbox bearings; Something in the structure or mounting disturbed during the blade replacement
- **Survival question:** Now that you’ve seen the Field balance check, does your explanation still hold? What in the check informs your decision?

**Released at the stage start:**

None.

**Checks the novice can ask for:**

| Check | Name the novice sees (aliases) | Result text | Records | Trigger |
| --- | --- | --- | --- | --- |
| s1-blade-pitch-check | **Blade pitch check**(Blade angle measurements, Compare the blade angles, How do the blade pitches compare?) | Blade pitch angles measured during a short stop: all six within 0.5° of each other. | R67 (document I3) |  |
| s1-field-balance-check | **Field balance check**(Fan balance test, Residual imbalance reading, What does the balance check show?) | Fan balance checked with a phase reference: within balance grade; once-per-revolution component about 0.6 mm/s. | R69 (document I3) | yes |

**Hints:**
1. Which single check would best confirm or rule out your explanation?
2. What would you expect that check to show if you’re right, and what would it mean for your explanation if it showed nothing wrong?
3. Consider the Field balance check.

**Held back until the reveal:** 8 records: R64, R65, R66, R68, R70, R71, R72, R73.

## Closing and exclusions

- Closing: outcomes R74; open questions none; reflections R75.
- Key terms (kept out of everything the novice sees before a reveal): loose mounting, knocked loose, mounting check, re-torque, re-torqued.

When it reads right: `tutor lesson approve data/lessons/fan_ct3_imbalance.json --capture-db data/db/t7_capture.db`.
