# Review sheet: pump_p101_handbuilt v1

- Lesson file `data/lessons/pump_p101_handbuilt.json` (NOT reviewed); case `pump-p101`, read from `data/db/harness/pump_low_flow_20261210T213740.db` (59 records).
- 1 stage(s), 3 checks, 12 brief items, 15 records excluded.
- No compile report found (a hand-built lesson, or compiled elsewhere).

## Checks before approval

**Structural checks:** all pass.

**Released context from the same answer as a later check (P2):** none.

**Checks from after the turning point:** 1:
- Check s1-operating-conditions (R31) comes after turning point R40 in the case, but the novice can ask for it before stage s1's turning point. Hold it back if it gives the turning point away.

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
| b1 | The account is from a senior mechanical technician at the Riverside water treatment plant. | R1 | document I1 |
| b2 | P-101 is one of two raw-water pumps that feed the plant from the intake well. | R2 | document I1 |
| b3 | P-101 is a 75 kW end-suction centrifugal pump. | R3 | document I1 |
| b4 | P-101 is on a flexible coupling. | R4 | document I1 |
| b5 | P-101 is rated at 380 m³/h. | R5 | document I1 |
| b6 | The coupling was replaced on 15 February. | R6 | document I1 |
| b7 | The vibration alarm limit is 2.0 mm/s. | R7 | document I1 |
| b8 | The standby pump, P-102, was in the workshop for a mechanical seal repair. | R35 | answer I5 |
| b9 | P-101 was the only raw-water pump available. | R36 | answer I5 |
| b10 | P-101 couldn't be taken out of service, so anything that needed a shutdown was out. | R37 | answer I5 |
| b11 | The condition-monitoring system raised a vibration alarm on P-101 at about 02:00. | R9 | document I1 |
| b12 | Velocity at the drive-end bearing rose from 0.8 mm/s to 2.4 mm/s over about three hours. | R8 | document I1 |

## Stage s1

- **Turning point:** R40 (turning_point, answer I6): "After the alignment came back fine, the technician “wasn't sure of anything for a while.”"
- **Frame before:** Shaft misalignment at the recently replaced coupling, fairly sure (about 70 percent).
- **Trigger:** R16 (evidence, document I1): "The offset and angularity results showed the technician that alignment was fine."
- **Frame after:** Not misalignment; for a while the technician wasn't sure of anything.
- **Behaviour change:** Stopped treating the coupling as the cause and looked for other clues.
- **Acceptable alternative frames:** Another mechanical fault, once misalignment is ruled out; A process or flow-related cause rather than a mechanical one
- **Survival question:** The alignment check is back. Does your explanation still hold? Say whether you keep it, change it or drop it, and why.

**Released at the stage start:**

None.

**Checks the novice can ask for:**

| Check | Name the novice sees (aliases) | Result text | Records | Trigger |
| --- | --- | --- | --- | --- |
| s1-alignment | **Laser alignment check**(alignment, alignment check, shaft alignment, coupling alignment, check the alignment, laser alignment) | Laser alignment check: offset 0.02 mm; angularity within tolerance. | R14 (document I1); R15 (document I1) | yes |
| s1-listen | **Listen to the pump**(noise, sound, listen, what does it sound like, go and look at the pump) | Standing next to the pump: a crackling noise from the suction side, like gravel going through the casing. | R57 (answer I12) |  |
| s1-operating-conditions | **Plant operating conditions**(operating conditions, plant demand, process conditions, when did the alarm happen, how was the pump being run) | The vibration alarm came during the overnight low-demand period. | R31 (answer I4, after the turning point) |  |

**Hints:**
1. You have an idea about the cause. Which single measurement on the pump would confirm it or rule it out?
2. If your explanation is right, what would you expect that measurement to show? And what would it mean if it showed nothing wrong?
3. Look at the laser alignment check.

**Held back until the reveal:** 24 records: R10, R11, R12, R56, R58, R59, R13, R16, R39, R40, R23, R24, R25, R17, R18, R26, R27, R28, R29, R19, R20, R32, R34, R44.

## Closing and exclusions

- Closing: outcomes R21, R22; open questions none; reflections R45, R46.
- Key terms (kept out of everything the novice sees before a reveal): recirculation, recirculate, recirculating, pump curve, on its curve, best efficiency point, BEP, operating point, minimum flow, low flow, hydraulic, throttle, throttled, impeller, variable-speed drive.
- Excluded R38: restates R11
- Excluded R41: restates R23
- Excluded R42: restates R24
- Excluded R43: restates R25
- Excluded R47: near-duplicate of R41
- Excluded R48: near-duplicate of R23
- Excluded R49: restates R24
- Excluded R50: restates R9
- Excluded R51: restates R12
- Excluded R52: restates R13
- Excluded R53: restates R23
- Excluded R54: restates R17
- Excluded R55: restates R19
- Excluded R30: restates R19
- Excluded R33: restates R20

When it reads right: `tutor lesson approve data/lessons/pump_p101_handbuilt.json --capture-db data/db/harness/pump_low_flow_20261210T213740.db`.
