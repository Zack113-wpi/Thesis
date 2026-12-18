# Review sheet: pump_p101_e2e v3

- Lesson file `data/db/e2e/pump_low_flow_20261217T031116/pump_p101_e2e.json` (NOT reviewed); case `pump-p101`, read from `data/db/e2e/pump_low_flow_20261217T031116/capture.db` (80 records).
- 1 stage(s), 7 checks, 9 brief items, 20 records excluded.
- Compile report: `data/db/e2e/pump_low_flow_20261217T031116/compile_report_v3.md` (its "For the reviewer" flags, including the LLM's choices and the similarity hits, are not repeated here).

## Checks before approval

**Structural checks:** all pass.

**Released context from the same answer as a later check (P2):** 3:
- R24, released at stage s1's start (item s1-1), came from the same answer (I2) as check s1-pump-flow-reading (R28). The expert may have learned it from that check: if it points to the next frame, move it into the check's result (as Q49 did).
- R25, released at stage s1's start (item s1-2), came from the same answer (I2) as check s1-pump-flow-reading (R28). The expert may have learned it from that check: if it points to the next frame, move it into the check's result (as Q49 did).
- R26, released at stage s1's start (item s1-3), came from the same answer (I2) as check s1-pump-flow-reading (R28). The expert may have learned it from that check: if it points to the next frame, move it into the check's result (as Q49 did).

**Checks from after the turning point:** 1:
- Check s1-vibration-after-valve-opening (R47) comes after turning point R32 in the case, but the novice can ask for it before stage s1's turning point. Hold it back if it gives the turning point away.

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
| b1 | Site: Riverside water treatment plant. Role: senior mechanical technician. | R1 | document I1 |
| b2 | P-101 is one of two raw-water pumps that feed the plant from the intake well. | R2 | document I1 |
| b3 | P-101 is a 75 kW end-suction centrifugal pump. | R3 | document I1 |
| b4 | P-101 has a flexible coupling. | R4 | document I1 |
| b5 | P-101 is rated at 380 m³/h. | R5 | document I1 |
| b6 | The coupling was replaced on 15 February. | R6 | document I1 |
| b7 | The vibration alarm limit is 2.0 mm/s. | R7 | document I1 |
| b8 | Drive-end bearing vibration velocity: 0.8 mm/s → 2.4 mm/s over about 3 h. | R8 | document I1 |
| b9 | The condition-monitoring system raised a vibration alarm on P-101 at about 02:00. | R9 | document I1 |

## Stage s1

- **Turning point:** R32 (turning_point, answer I3): "I stopped treating the vibration as a mechanical fault and started looking at where the pump was running on its curve."
- **Frame before:** I was treating the vibration as a mechanical fault and working through alignment and the bearings; before the laser check, I was about 70% sure it was alignment.
- **Trigger:** R31 (cue, answer I3): "The valve was the point where I stopped treating it as a mechanical fault."
- **Frame after:** I saw the vibration as coming from the pump running too far back on its curve, with recirculation inside the impeller.
- **Behaviour change:** Instead of doing more mechanical checks, I set up a throttle test at three flow rates to see whether the vibration followed the flow.
- **Acceptable alternative frames:** Flow-dependent hydraulic vibration, with the exact mechanism still unknown; A mechanical issue whose vibration changes with pump load, rather than a fixed alignment fault alone
- **Survival question:** Now that you’ve seen Vibration after valve opening, does your explanation still hold? What would you keep or revise?

**Released at the stage start:**

| Item | Text shown | Record | From |
| --- | --- | --- | --- |
| s1-1 | One filter bed was out for media replacement. | R24 | answer I2 |
| s1-2 | Plant demand was low. | R25 | answer I2 |
| s1-3 | P-101 had been throttled back for days. | R26 | answer I2 |

**Checks the novice can ask for:**

| Check | Name the novice sees (aliases) | Result text | Records | Trigger |
| --- | --- | --- | --- | --- |
| s1-laser-alignment-check | **Laser alignment check**(Coupling alignment, Shaft offset and angularity, What did the laser alignment measure?) | Laser alignment: The offset was 0.02 mm, and angularity was within tolerance. | R14 (document I1); R15 (document I1) |  |
| s1-drive-end-bearing-temperature | **Drive-end bearing temperature**(Bearing temperature reading, Drive-end temperature, How hot was the drive-end bearing?) | Drive-end bearing temperature: 42 °C. | R78 (answer I22) |  |
| s1-vibration-spectrum | **Vibration spectrum**(Vibration frequency plot, Spectrum reading, What frequencies showed up in the vibration data?) | Vibration spectrum: The spectrum showed broad-band noise. | R79 (answer I22) |  |
| s1-pump-flow-reading | **Pump flow reading**(Flow meter reading, P-101 output flow, How much water was the pump delivering?) | Pump flow: P-101 was delivering about 110 m³/h. | R28 (answer I2) |  |
| s1-throttle-test | **Throttle test**(Vibration at different flow rates, Three-flow-rate test, What were the vibration readings during the throttle test?) | Vibration by flow rate: Vibration fell to 0.9 mm/s above about 60% of design flow. | R18 (document I1) |  |
| s1-vibration-alarm-timing | **Vibration alarm timing**(Alarm time, Vibration alarm timestamp, When did the vibration alarm come in?) | Vibration alarm timing: The alarm came in at about two in the morning. | R54 (answer I10) |  |
| s1-vibration-after-valve-opening | **Vibration after valve opening**(Discharge valve opening observation, Vibration during the clear-well top-up, What did the vibration readout show after the valve was opened farther?) | Vibration after the discharge valve was opened a bit more: The reading dropped from about 2.4 mm/s to 1.6 mm/s within a minute. | R47 (answer I7, after the turning point) | yes |

**Hints:**
1. Which single check would best confirm or rule out your explanation?
2. What would you expect that check to show if you’re right, and what would it mean if it showed nothing wrong?
3. Take a look at the check called Vibration after valve opening.

**Held back until the reveal:** 34 records: R43, R10, R11, R12, R63, R64, R13, R77, R80, R71, R72, R16, R27, R29, R17, R30, R31, R32, R33, R34, R46, R48, R35, R36, R37, R38, R39, R40, R19, R20, R21, R42, R44, R45.

## Closing and exclusions

- Closing: outcomes R22, R23; open questions none; reflections R65, R60, R61, R62.
- Key terms (kept out of everything the novice sees before a reveal): low-flow operation, recirculation, recirculate, recirculating, recirculated, minimum-flow setpoint, smaller impeller, variable-speed drive, VSD.
- Excluded R73: restates R47 (pair checker: Both records describe packing up the alignment kit around 11:00; the new record omits the vibration observation and adds no detail.)
- Excluded R74: near-duplicate of R46
- Excluded R75: restates R47 (pair checker: Both describe the valve being opened while the vibration readout was being watched around 11:00; the new record omits the drop in vibration and adds no new detail.)
- Excluded R76: restates R47 (pair checker: Both records describe the vibration dropping from about 2.4 to 1.6 mm/s within a minute after the discharge valve was opened further; the new record adds no detail.)
- Excluded R50: restates R47 (pair checker: Both describe the valve being opened further while packing up the alignment kit around 11:00; the new record adds no detail.)
- Excluded R51: restates R46 (pair checker: Both records describe the operator opening the discharge valve a bit more to top up the clear-well around 11:00.)
- Excluded R52: restates R47 (pair checker: Both describe the vibration readout dropping within a minute after the discharge valve was opened further around 11:00; the earlier record additionally gives the readings, about 2.4 to 1.6 mm/s.)
- Excluded R53: restates R8 (pair checker: Both report the drive-end bearing velocity rising from 0.8 to 2.4 mm/s over about three hours; the new record adds no detail.)
- Excluded R49: restates R17 (pair checker: Both describe running the throttle test at three flow rates; the earlier record additionally says vibration was recorded at each rate and gives the time as around midday.)
- Excluded R66: near-duplicate of R50
- Excluded R67: restates R47 (pair checker: Both records describe the vibration readout dropping from about 2.4 to 1.6 mm/s within a minute after the discharge valve was opened further, around 11:00.)
- Excluded R68: restates R48 (pair checker: Both state that a misaligned coupling is unaffected by how far the valve is open; the new record omits the earlier drop observation and time.)
- Excluded R69: near-duplicate of R46
- Excluded R70: near-duplicate of R68
- Excluded R41: restates R35 (pair checker: Both say the throttle test was intended to determine whether the vibration followed the flow; the new record adds no detail.)
- Excluded R55: restates R36 (pair checker: Both identify a smaller impeller as a proper fix for the pump’s low-flow condition, with no added detail.)
- Excluded R56: restates R37 (pair checker: Both records identify a variable-speed drive as a proper fix for matching the pump to the low flow.)
- Excluded R57: restates R38 (pair checker: Both records say that choosing either the smaller impeller or the variable-speed drive would have required shutting the pump down.)
- Excluded R58: restates R39 (pair checker: Both records say that each option—the smaller impeller and the variable-speed drive—would have required a capital request.)
- Excluded R59: restates R40 (pair checker: Both records say the same control-room actions could be done that afternoon; the new record adds no detail.)

When it reads right: `tutor lesson approve data/db/e2e/pump_low_flow_20261217T031116/pump_p101_e2e.json --capture-db data/db/e2e/pump_low_flow_20261217T031116/capture.db`.
