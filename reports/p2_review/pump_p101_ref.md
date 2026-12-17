# Review sheet: pump_p101_ref v1

- Lesson file `data/lessons/pump_p101_ref.json` (NOT reviewed); case `pump-p101-ref`, read from `data/db/t7_capture.db` (35 records).
- 2 stage(s), 7 checks, 8 brief items, 0 records excluded.
- Compile report: `reports/t6_compile_pump_p101_ref.md` (its "For the reviewer" flags, including the LLM's choices and the similarity hits, are not repeated here).

## Checks before approval

**Structural checks:** all pass.

**Released context from the same answer as a later check (P2):** none.

**Checks from after the turning point:** 4:
- Check s1-drive-end-bearing-temperature (R17) comes after turning point R16 in the case, but the novice can ask for it before stage s1's turning point. Hold it back if it gives the turning point away.
- Check s1-vibration-spectrum-check (R18) comes after turning point R16 in the case, but the novice can ask for it before stage s1's turning point. Hold it back if it gives the turning point away.
- Check s2-pump-discharge-flow (R25) comes after turning point R23 in the case, but the novice can ask for it before stage s2's turning point. Hold it back if it gives the turning point away.
- Check s2-throttle-test (R27) comes after turning point R23 in the case, but the novice can ask for it before stage s2's turning point. Hold it back if it gives the turning point away.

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
| b1 | P-101 is one of two raw-water pumps that feed the Riverside water treatment plant from the intake well. | R1 | document I1 |
| b2 | P-101 is a 75 kW end-suction centrifugal pump with a flexible coupling and a rated flow of 380 m³/h. | R2 | document I1 |
| b3 | The coupling on P-101 was replaced on 15 February. | R3 | document I1 |
| b4 | The vibration alarm limit on P-101 is 2.0 mm/s. | R4 | document I1 |
| b5 | One filter bed was out for media replacement. Plant demand was low, and P-101 had been throttled back for days. | R5 | document I1 |
| b6 | P-101 had to remain in service. The standby pump, P-102, was in the workshop for a mechanical seal repair. | R6 | document I1 |
| b7 | The condition-monitoring system raised a vibration alarm on P-101 at about 02:00 during the overnight low-demand period. | R7 | document I1 |
| b8 | Drive-end bearing vibration velocity: 0.8 mm/s → 2.4 mm/s over about 3 h. | R8 | document I1 |

## Stage s1

- **Turning point:** R16 (turning_point, document I1): "After the alignment came back fine, the technician dropped misalignment and "wasn't sure of anything for a while"."
- **Frame before:** The technician was about 70 percent sure that shaft misalignment at the recently replaced coupling was causing the vibration.
- **Trigger:** R15 (cue, document I1): "The alignment came back fine."
- **Frame after:** Not shaft misalignment; the cause was unknown. The technician still suspected a mechanical fault, with the drive-end bearing the remaining suspect.
- **Behaviour change:** The technician stopped working on the coupling and looked for another explanation.
- **Acceptable alternative frames:** Possible drive-end bearing fault, not yet confirmed; Possible recirculation inside the impeller during prolonged low-flow operation
- **Survival question:** After seeing the Laser alignment check, does your explanation still hold? What about the check makes you keep or revise it?

**Released at the stage start:**

None.

**Checks the novice can ask for:**

| Check | Name the novice sees (aliases) | Result text | Records | Trigger |
| --- | --- | --- | --- | --- |
| s1-pump-sound-check | **Pump sound check**(What did the pump sound like?, Listen beside the pump, Noise at the pump) | Pump sound: Before the alignment check, a crackling noise like gravel going through the casing was audible from the suction side. | R12 (document I1) |  |
| s1-laser-alignment-check | **Laser alignment check**(Coupling alignment readings, What were the alignment measurements?, Check offset and angularity) | Laser alignment: offset 0.02 mm; angularity within tolerance. | R14 (document I1) | yes |
| s1-drive-end-bearing-temperature | **Drive-end bearing temperature**(Bearing temperature reading, What was the bearing temperature?, Check how warm the drive-end bearing was) | Drive-end bearing temperature: 42 °C. | R17 (document I1, after the turning point) |  |
| s1-vibration-spectrum-check | **Vibration spectrum check**(Vibration frequency readings, What did the spectrum show?, Check the vibration peaks) | Vibration spectrum: broad-band; no peaks at the bearing defect frequencies. | R18 (document I1, after the turning point) |  |

**Hints:**
1. Which single check would best confirm or rule out your explanation?
2. What would you expect that check to show if you were right, and what would it mean for your explanation if it showed nothing wrong?
3. Try the Laser alignment check.

**Held back until the reveal:** 6 records: R9, R10, R11, R13, R15, R16.

## Stage s2

- **Turning point:** R23 (turning_point, document I1): "The valve was the point where the technician stopped treating it as a mechanical fault and saw it as the pump running too far back on its curve."
- **Frame before:** The technician treated the vibration as a mechanical fault, initially suspecting shaft misalignment at the recently replaced coupling with about 70 percent confidence, then considering a failing drive-end bearing.
- **Trigger:** R22 (cue, document I1): "The vibration followed the discharge valve: "A misaligned coupling doesn't care how far the valve is open.""
- **Frame after:** It was a hydraulic problem. The pump was running too far back on its curve, with recirculation inside the impeller.
- **Behaviour change:** The technician stopped the mechanical checks, looked at the flow meter, and set up a throttle test to see whether vibration changed with flow.
- **Acceptable alternative frames:** A flow-dependent pump problem, with the specific mechanism still unknown; Cavitation as a working hypothesis, given the gravel-like sound
- **Survival question:** After seeing the Discharge valve response check, does your explanation still hold? What about the check makes you keep or revise it?

**Released at the stage start:**

| Item | Text shown | Record | From |
| --- | --- | --- | --- |
| s2-1 | Around 11:00, the team was packing up the alignment kit. | R20 | document I1 |

**Checks the novice can ask for:**

| Check | Name the novice sees (aliases) | Result text | Records | Trigger |
| --- | --- | --- | --- | --- |
| s2-discharge-valve-response | **Discharge valve response**(Vibration during valve movement, What happened when the discharge valve was opened?, Drive-end readings before and after the valve adjustment) | Drive-end vibration: about 2.4 → 1.6 mm/s within a minute of the discharge valve opening further. The operator opened the valve to top up the clear-well. | R21 (document I1) | yes |
| s2-pump-discharge-flow | **Pump discharge flow**(P-101 flow reading, How much water was P-101 pumping?, Pump delivery rate) | P-101 discharge flow: about 110 m³/h. Rated flow was 380 m³/h. | R25 (document I1, after the turning point) |  |
| s2-throttle-test | **Throttle test**(Vibration at different flow rates, What were the throttle test readings?, Compare vibration across flow settings) | Throttle test vibration: 0.9 mm/s above about 60 % of design flow (three flow rates, 12:30-14:00). | R27 (document I1, after the turning point) |  |

**Hints:**
1. What single check would best confirm or rule out your explanation?
2. What would you expect that check to show if you’re right, and what would it mean for your explanation if it showed nothing wrong?
3. Take a look at the Discharge valve response check.

**Held back until the reveal:** 10 records: R19, R22, R23, R24, R26, R28, R29, R30, R31, R32.

## Closing and exclusions

- Closing: outcomes R33; open questions none; reflections R34, R35.
- Key terms (kept out of everything the novice sees before a reveal): hydraulic problem, back on its curve, recirculation, recirculate, recirculating, smaller impeller, variable-speed drive, VSD, minimum-flow setpoint.

When it reads right: `tutor lesson approve data/lessons/pump_p101_ref.json --capture-db data/db/t7_capture.db`.
