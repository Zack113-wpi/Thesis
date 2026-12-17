# Review sheet: pump_p101 v1

- Lesson file `data/lessons/pump_p101.json` (NOT reviewed); case `pump-p101`, read from `data/db/harness/pump_low_flow_20261210T213740.db` (59 records).
- 1 stage(s), 4 checks, 10 brief items, 16 records excluded.
- Compile report: `reports/t6_compile_pump_p101.md` (its "For the reviewer" flags, including the LLM's choices and the similarity hits, are not repeated here).

## Checks before approval

**Structural checks:** all pass.

**Released context from the same answer as a later check (P2):** none.

**Checks from after the turning point:** 2:
- Check s1-discharge-valve-vibration-check (R24) comes after turning point R40 in the case, but the novice can ask for it before stage s1's turning point. Hold it back if it gives the turning point away.
- Check s1-throttle-test (R18) comes after turning point R40 in the case, but the novice can ask for it before stage s1's turning point. Hold it back if it gives the turning point away.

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
| b1 | The account is from a senior mechanical technician at Riverside water treatment plant. | R1 | document I1 |
| b2 | P-101 is one of two raw-water pumps that feed the plant from the intake well. | R2 | document I1 |
| b3 | P-101 is a 75 kW end-suction centrifugal pump. | R3 | document I1 |
| b4 | P-101 is on a flexible coupling. | R4 | document I1 |
| b5 | P-101 is rated at 380 m³/h. | R5 | document I1 |
| b6 | The coupling was replaced on 15 February. | R6 | document I1 |
| b7 | The vibration alarm limit is 2.0 mm/s. | R7 | document I1 |
| b8 | P-101 could not be taken out of service. Checks requiring a shutdown were not available. | R37 | answer I5 |
| b9 | Drive-end bearing vibration velocity: 0.8 mm/s -> 2.4 mm/s over about three hours. | R8 | document I1 |
| b10 | The condition-monitoring system raised a vibration alarm on P-101 at about 02:00. | R9 | document I1 |

## Stage s1

- **Turning point:** R40 (turning_point, answer I6): "After the alignment came back fine, the technician “wasn't sure of anything for a while.”"
- **Frame before:** The technician was fairly sure shaft misalignment was causing the vibration—“maybe 70 percent.”
- **Trigger:** R16 (evidence, document I1): "The offset and angularity results showed the technician that alignment was fine."
- **Frame after:** Not shaft misalignment; the cause was unknown.
- **Behaviour change:** After an operator opened the discharge valve and the vibration dropped, the team shifted to testing how vibration changed with flow, recording it at three different flow rates.
- **Acceptable alternative frames:** Vibration from operating the pump at too low a flow; Possible cavitation, suggested by the gravel-like suction-side noise
- **Survival question:** After seeing the Laser alignment check, does your explanation still hold? What about the check makes you keep or revise it?

**Released at the stage start:**

| Item | Text shown | Record | From |
| --- | --- | --- | --- |
| s1-1 | The standby pump, P-102, was in the workshop for a mechanical seal repair. | R35 | answer I5 |
| s1-2 | P-101 was the only raw-water pump available. | R36 | answer I5 |

**Checks the novice can ask for:**

| Check | Name the novice sees (aliases) | Result text | Records | Trigger |
| --- | --- | --- | --- | --- |
| s1-pump-sound-check | **Pump sound check**(What does the pump sound like?, Listen beside the pump, Check the operating noise) | Pump sound: A crackling noise came from the suction side, like gravel going through the casing. | R57 (answer I12) |  |
| s1-laser-alignment-check | **Laser alignment check**(Check the coupling alignment, What are the offset and angularity?, Show the laser alignment readings) | Laser alignment: The offset was 0.02 mm. The angularity was within tolerance. | R14 (document I1); R15 (document I1) | yes |
| s1-discharge-valve-vibration-check | **Discharge valve vibration check**(What did the vibration readout show when the valve opened further?, Vibration before and after opening the discharge valve, Check vibration during the valve adjustment) | Vibration after the discharge valve was opened further: about 2.4 mm/s -> 1.6 mm/s within a minute. | R24 (answer I2, after the turning point) |  |
| s1-throttle-test | **Throttle test**(Check vibration at different flow rates, What were the vibration readings during the flow test?, Compare vibration across flow settings) | Vibration during the throttle test: 0.9 mm/s above about 60 % of design flow. | R18 (document I1, after the turning point) |  |

**Hints:**
1. Which single check would best confirm or rule out your explanation?
2. What would you expect that check to show if you're right, and what would it mean if it showed nothing wrong?
3. Try the Laser alignment check.

**Held back until the reveal:** 22 records: R32, R10, R11, R12, R56, R58, R59, R13, R16, R39, R40, R23, R25, R17, R26, R27, R28, R29, R19, R20, R34, R44.

## Closing and exclusions

- Closing: outcomes R21, R22; open questions none; reflections R45, R46.
- Key terms (kept out of everything the novice sees before a reveal): low-flow operation, cavitation, cavitate, cavitating, vapor bubble, bubble collapse, recirculation, recirculate, recirculated, minimum-flow setpoint, minimum-flow bypass, smaller impeller, impeller trim, variable-speed drive, VSD, variable-frequency drive, VFD.
- Excluded R38: restates R11 (pair checker: Both records state that the recently replaced coupling led the technician to suspect shaft misalignment.)
- Excluded R41: restates R23 (pair checker: Both records describe the operator opening the discharge valve a bit more; the new record adds that this happened while the alignment kit was being packed up.)
- Excluded R42: restates R24 (pair checker: Both records describe the vibration reading dropping from about 2.4 to 1.6 mm/s within a minute after the discharge valve was opened further.)
- Excluded R43: restates R25 (pair checker: Both records state that a misaligned coupling would not depend on how far the valve is open.)
- Excluded R50: restates R9 (pair checker: Both records report the P-101 vibration alarm at about 02:00; the new record adds the date, 1 March.)
- Excluded R51: restates R12 (pair checker: Both records say the expert/technician came in at 07:00; the earlier record also notes the request for a laser alignment check.)
- Excluded R52: restates R13 (pair checker: Both records refer to the alignment check; the new record adds that it was at 09:00.)
- Excluded R53: restates R23 (pair checker: Both records describe the discharge valve being opened; the new record adds that it happened around 11:00, before the throttle test.)
- Excluded R54: restates R17 (pair checker: Both records describe the same throttle test; the new record adds when it ran.)
- Excluded R55: restates R19 (pair checker: Both refer to the change to P-101’s minimum-flow setpoint; the new record adds that it occurred at 15:00.)
- Excluded R47: near-duplicate of R41
- Excluded R48: near-duplicate of R23
- Excluded R49: restates R24 (pair checker: Both records describe the vibration dropping from about 2.4 to 1.6 mm/s within a minute after the discharge valve was opened further.)
- Excluded R30: restates R19 (pair checker: Both concern raising the minimum-flow setpoint and recirculating excess flow to the intake well; the new record adds that it could be done that afternoon from the control room.)
- Excluded R31: restates R9 (pair checker: Both describe the P-101 vibration alarm during the overnight period; the new record adds that demand was low.)
- Excluded R33: restates R20 (pair checker: Both report vibration below 1.0 mm/s after the minimum-flow change; the new record adds that it remained so for 24 hours, including the overnight low-demand period.)

When it reads right: `tutor lesson approve data/lessons/pump_p101.json --capture-db data/db/harness/pump_low_flow_20261210T213740.db`.
