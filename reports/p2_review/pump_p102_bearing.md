# Review sheet: pump_p102_bearing v1

- Lesson file `data/lessons/pump_p102_bearing.json` (NOT reviewed); case `pump-p102-bearing`, read from `data/db/t7_capture.db` (16 records).
- 1 stage(s), 2 checks, 5 brief items, 0 records excluded.
- Compile report: `reports/t7_compile_pump_p102_bearing.md` (its "For the reviewer" flags, including the LLM's choices and the similarity hits, are not repeated here).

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
| b1 | P-102 is the second of two raw-water pumps that feed the Riverside water treatment plant from the intake well. | R76 | document I4 |
| b2 | P-102 is the same model as P-101: a 75 kW end-suction centrifugal pump on a flexible coupling, rated at 380 m³/h. Its vibration alarm limit is 2.0 mm/s. | R77 | document I4 |
| b3 | P-102 returned from the workshop on 14 April after a mechanical seal repair. | R78 | document I4 |
| b4 | After P-102 returned, the drive-end vibration readings rose (about 0.9 mm/s → 1.8 mm/s over a week). The readings stayed below the alarm limit. | R79 | document I4 |
| b5 | Operators reported a high-pitched squeal from the drive end of P-102 at start-up. | R80 | document I4 |

## Stage s1

- **Turning point:** R87 (turning_point, document I4): "With the spectrum clean, the bearing idea fell apart, and the technician "had nothing for a bit"."
- **Frame before:** The technician was about 80 percent sure the drive-end bearing had been damaged when the pump was stripped for the seal repair.
- **Trigger:** R86 (cue, document I4): "The spectrum was clean of bearing defect frequencies."
- **Frame after:** Not the drive-end bearing; the cause was unknown.
- **Behaviour change:** The technician stopped investigating the drive-end bearing and turned to other parts disturbed during the seal repair.
- **Acceptable alternative frames:** Possible rubbing at the new mechanical seal
- **Survival question:** Now that you've seen the Drive-end vibration spectrum, does your explanation still hold? What about the check makes you keep or revise it?

**Released at the stage start:**

None.

**Checks the novice can ask for:**

| Check | Name the novice sees (aliases) | Result text | Records | Trigger |
| --- | --- | --- | --- | --- |
| s1-drive-end-bearing-temperature | **Drive-end bearing temperature**(Bearing temperature, How hot is the drive-end bearing?, Drive-end temperature reading) | Drive-end bearing temperature: 41 °C. | R83 (document I4) |  |
| s1-drive-end-vibration-spectrum | **Drive-end vibration spectrum**(Bearing vibration spectrum, What frequencies are in the vibration?, Drive-end frequency analysis) | Vibration spectrum at the drive-end bearing: no bearing defect frequencies; low broad-band noise. | R85 (document I4) | yes |

**Hints:**
1. Which single check would best confirm or rule out your explanation?
2. What would you expect that check to show if you're right? What would it mean if it showed nothing wrong?
3. Request the Drive-end vibration spectrum.

**Held back until the reveal:** 7 records: R81, R82, R84, R86, R87, R88, R89.

## Closing and exclusions

- Closing: outcomes R90; open questions none; reflections R91.
- Key terms (kept out of everything the novice sees before a reveal): seal rubbing, rubbing, seal gland.

When it reads right: `tutor lesson approve data/lessons/pump_p102_bearing.json --capture-db data/db/t7_capture.db`.
