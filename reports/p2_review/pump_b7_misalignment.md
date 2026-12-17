# Review sheet: pump_b7_misalignment v1

- Lesson file `data/lessons/pump_b7_misalignment.json` (NOT reviewed); case `pump-b7-misalignment`, read from `data/db/t7_capture.db` (23 records).
- 1 stage(s), 3 checks, 7 brief items, 0 records excluded.
- Compile report: `reports/t7_compile_pump_b7_misalignment.md` (its "For the reviewer" flags, including the LLM's choices and the similarity hits, are not repeated here).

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
| b1 | B-7 is one of three booster pumps at the Hillside pumping station. It lifts treated water to the hill reservoir. | R36 | document I2 |
| b2 | B-7 is a 55 kW end-suction centrifugal pump on a flexible coupling, rated at 220 m³/h. | R37 | document I2 |
| b3 | The vibration alarm limit on B-7 is 2.5 mm/s. | R38 | document I2 |
| b4 | The B-7 motor was replaced after a winding fault on 3 May. The coupling was refitted at the same time. | R39 | document I2 |
| b5 | The condition-monitoring system raised a vibration alarm on B-7 at about 06:40. | R40 | document I2 |
| b6 | Drive-end bearing vibration velocity: about 1.1 mm/s before the motor job → 3.1 mm/s. | R41 | document I2 |
| b7 | A low, rhythmic growl came from the drive end of the pump. | R42 | document I2 |

## Stage s1

- **Turning point:** R52 (turning_point, document I2): "When the alignment came back well out of tolerance, the technician stopped treating it as a bearing problem and saw the warm bearing and the growl as what misalignment does to a bearing."
- **Frame before:** The technician was about 60 percent sure the drive-end bearing was worn.
- **Trigger:** R51 (cue, document I2): "The alignment was well out of tolerance."
- **Frame after:** The motor replacement had left the motor misaligned. The warm bearing and the growl were effects of the misalignment, not signs that the bearing was the original cause.
- **Behaviour change:** The technician had the motor realigned to within 0.03 mm and kept the bearing in service under watch instead of ordering a bearing change.
- **Acceptable alternative frames:** Coupling refit fault, with the exact installation error still unknown; Motor installation fault as the leading explanation, with motor imbalance still a possible contributor; Coupling offset as the likely source of the new symptoms, with pre-existing bearing wear still possible
- **Survival question:** After seeing the Laser alignment check, does your explanation still hold? What about the check makes you keep or revise it?

**Released at the stage start:**

None.

**Checks the novice can ask for:**

| Check | Name the novice sees (aliases) | Result text | Records | Trigger |
| --- | --- | --- | --- | --- |
| s1-drive-end-bearing-temperature | **Drive-end bearing temperature**(Bearing temperature, Infrared temperature check, What is the temperature at the drive-end bearing?) | Drive-end bearing temperature: 61 °C (usually about 45 °C). | R46 (document I2) |  |
| s1-discharge-flow-and-valve-position | **Discharge flow and valve position**(Discharge conditions, Pump output and valve setting, What's the discharge flow and how far open is the valve?) | Discharge flow and valve position: about 210 m³/h; discharge valve fully open. | R48 (document I2) |  |
| s1-laser-alignment-check | **Laser alignment check**(Coupling alignment, Pump and motor alignment, What's the offset at the coupling?) | Laser alignment check: parallel offset 0.42 mm (tolerance 0.05 mm). | R50 (document I2) | yes |

**Hints:**
1. Which single check would best confirm or rule out your explanation?
2. What would you expect that check to show if you’re right, and what would it mean if it showed nothing wrong?
3. Ask for the Laser alignment check.

**Held back until the reveal:** 10 records: R43, R44, R45, R47, R49, R51, R52, R53, R54, R55.

## Closing and exclusions

- Closing: outcomes R56; open questions none; reflections R57, R58.
- Key terms (kept out of everything the novice sees before a reveal): misalignment, misaligned, out of line, parallel misalignment, bearing load, bearing loading, loading the drive-end bearing, realign, realigned, realignment.

When it reads right: `tutor lesson approve data/lessons/pump_b7_misalignment.json --capture-db data/db/t7_capture.db`.
