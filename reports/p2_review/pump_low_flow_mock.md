# Review sheet: pump_low_flow_mock v1

- Lesson file `data/lessons/pump_low_flow_mock.json` (NOT reviewed); case `pump-p101-ref`, read from `data/db/t7_capture.db` (35 records).
- 2 stage(s), 8 checks, 7 brief items, 0 records excluded.
- No compile report found (a hand-built lesson, or compiled elsewhere).

## Checks before approval

**Structural checks:** all pass.

**Released context from the same answer as a later check (P2):** none.

**Checks from after the turning point:** 4:
- Check s1-bearing-temperature (R17) comes after turning point R16 in the case, but the novice can ask for it before stage s1's turning point. Hold it back if it gives the turning point away.
- Check s1-spectrum (R18) comes after turning point R16 in the case, but the novice can ask for it before stage s1's turning point. Hold it back if it gives the turning point away.
- Check s1-flow (R25) comes after turning point R16 in the case, but the novice can ask for it before stage s1's turning point. Hold it back if it gives the turning point away.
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
| b2 | P-101: 75 kW end-suction centrifugal pump on a flexible coupling, rated at 380 m³/h. | R2 | document I1 |
| b3 | Vibration alarm limit on P-101: 2.0 mm/s. | R4 | document I1 |
| b4 | Maintenance history: the coupling on P-101 was replaced on 15 February. | R3 | document I1 |
| b5 | The standby pump, P-102, is in the workshop for a mechanical seal repair. P-101 is the only raw-water pump available and cannot be taken out of service. | R6 | document I1 |
| b6 | 1 March, about 02:00 (overnight, a low-demand period): the condition-monitoring system raised a vibration alarm on P-101. | R7 | document I1 |
| b7 | Drive-end bearing vibration velocity: 0.8 mm/s → 2.4 mm/s over about 3 hours before the alarm. | R8 | document I1 |

## Stage s1

- **Turning point:** R16 (turning_point, document I1): "After the alignment came back fine, the technician dropped misalignment and "wasn't sure of anything for a while"."
- **Frame before:** Shaft misalignment at the recently replaced coupling, about 70 percent sure.
- **Trigger:** R15 (cue, document I1): "The alignment came back fine."
- **Frame after:** Not misalignment. The cause was unknown and still thought of as a mechanical fault, with the bearings the remaining suspect.
- **Behaviour change:** Stopped working on the coupling and looked for another explanation.
- **Acceptable alternative frames:** A failing drive-end bearing or another mechanical fault, once misalignment is ruled out; A process or flow-related cause rather than a mechanical one
- **Survival question:** The alignment check is back. Does your explanation still hold? Say whether you keep it, change it or drop it, and why.

**Released at the stage start:**

None.

**Checks the novice can ask for:**

| Check | Name the novice sees (aliases) | Result text | Records | Trigger |
| --- | --- | --- | --- | --- |
| s1-alignment | **Laser alignment check**(alignment, alignment check, shaft alignment, coupling alignment, check the alignment, laser alignment) | Laser alignment check at 09:00: offset 0.02 mm; angularity within tolerance. | R14 (document I1) | yes |
| s1-bearing-temperature | **Bearing temperature**(bearing temperature, drive-end bearing temperature, temperature, is the bearing hot) | Drive-end bearing temperature: 42 °C. | R17 (document I1, after the turning point) |  |
| s1-spectrum | **Vibration spectrum**(spectrum, FFT, frequency analysis, vibration analysis, bearing defect frequencies) | Vibration spectrum: broad-band noise; no peaks at the bearing defect frequencies. | R18 (document I1, after the turning point) |  |
| s1-listen | **Listen to the pump**(noise, sound, listen, what does it sound like, go and look at the pump) | Standing next to the pump: a crackling noise, like gravel going through the casing, from the suction side. | R12 (document I1) |  |
| s1-flow | **Flow rate**(flow, flow meter, discharge flow, how much is it pumping, throughput) | Flow meter on P-101: about 110 m³/h. | R25 (document I1, after the turning point) |  |
| s1-operating-conditions | **Plant operating conditions**(operating conditions, plant demand, process conditions, recent changes in operation, how was the pump being run) | One filter bed is out for media replacement, so plant demand is low; P-101 has been throttled back for several days. | R5 (document I1) |  |

**Hints:**
1. You have an idea about the cause. Which single measurement on the pump would confirm it or rule it out?
2. If your explanation is right, what would you expect that measurement to show? And what would it mean if it showed nothing wrong?
3. Look at the laser alignment check that was done at 09:00.

**Held back until the reveal:** 7 records: R9, R10, R11, R13, R15, R16, R19.

## Stage s2

- **Turning point:** R23 (turning_point, document I1): "The valve was the point where the technician stopped treating it as a mechanical fault and saw it as the pump running too far back on its curve."
- **Frame before:** A mechanical fault, worked through as alignment and then the bearings.
- **Trigger:** R22 (cue, document I1): "The vibration followed the discharge valve: "A misaligned coupling doesn't care how far the valve is open.""
- **Frame after:** A hydraulic problem. The pump was running too far back on its curve, with recirculation inside the impeller.
- **Behaviour change:** Stopped the mechanical checks, looked at the flow meter and set up a throttle test to see whether the vibration followed the flow.
- **Acceptable alternative frames:** Cavitation or another flow-dependent cause in the pump itself; The pump running far from its design flow
- **Survival question:** The vibration changed within a minute of the valve opening. Does your explanation account for that? Does it still hold?

**Released at the stage start:**

| Item | Text shown | Record | From |
| --- | --- | --- | --- |
| s2-1 | Around 11:00 the team is packing up the alignment kit. | R20 | document I1 |

**Checks the novice can ask for:**

| Check | Name the novice sees (aliases) | Result text | Records | Trigger |
| --- | --- | --- | --- | --- |
| s2-valve | **Discharge valve position**(discharge valve, valve, open the discharge valve, change the valve position, increase the flow, what happens if we open the valve, operator action at 11:00) | About 11:00: an operator opened the discharge valve a bit more to top up the clear-well. Drive-end vibration went from about 2.4 to 1.6 mm/s within a minute. | R21 (document I1) | yes |
| s2-throttle-test | **Throttle test (vibration at several flow rates)**(throttle test, vibration at different flows, run at different flow rates, flow test, vary the flow) | Vibration recorded at three flow rates, 12:30-14:00: above about 60 % of design flow it fell to 0.9 mm/s. | R27 (document I1, after the turning point) |  |

**Hints:**
1. So far the checks have been about the machine itself. How was the pump being operated when the alarm came in? There are checks on that you have not asked for yet.
2. If the cause were purely mechanical, would the vibration change when the flow through the pump changes? What would you expect to see?
3. Look at what happened to the vibration when the operator opened the discharge valve at about 11:00.

**Held back until the reveal:** 9 records: R22, R23, R24, R26, R28, R29, R30, R31, R32.

## Closing and exclusions

- Closing: outcomes R33; open questions none; reflections R34, R35.
- Key terms (kept out of everything the novice sees before a reveal): recirculation, recirculate, recirculating, pump curve, on its curve, best efficiency point, BEP, operating point, minimum flow, low flow, hydraulic.

When it reads right: `tutor lesson approve data/lessons/pump_low_flow_mock.json --capture-db data/db/t7_capture.db`.
