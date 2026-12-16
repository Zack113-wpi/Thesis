# Lesson diff: pump_low_flow_mock and pump_p101_ref

Case `pump-p101-ref`. A = `pump_low_flow_mock` (v1, reviewed: false), B = `pump_p101_ref` (v1, reviewed: false).

## Placement

32 of 35 records are placed alike (same kind and stage; check and item IDs aside).

| Record | Type | A | B | Content |
| --- | --- | --- | --- | --- |
| R5 | observation | s1 check s1-operating-conditions | brief b5 | One filter bed was out for media replacement, so plant demand was low and P-101 had been … |
| R19 | evidence | s1 held | s2 held | With the bearing temperature normal and a broad-band spectrum, the technician did not ord… |
| R25 | observation | s1 check s1-flow | s2 check s2-pump-discharge-flow | P-101 was putting out only about 110 m³/h, under a third of its 380 m³/h rating. |

## Stages and triggers

| Stage | Turning point (A / B) | Trigger record (A / B) | Trigger check A | Trigger check B |
| --- | --- | --- | --- | --- |
| 1 | R16 / R16 | R15 / R15 | s1-alignment (R14) | s1-laser-alignment-check (R14) |
| 2 | R23 / R23 | R22 / R22 | s2-valve (R21) | s2-discharge-valve-response (R21) |

## Checks

Matched by a shared source record.

| A check | B check | A name | B name | A result | B result |
| --- | --- | --- | --- | --- | --- |
| s1-alignment (R14) | s1-laser-alignment-check (R14) | Laser alignment check | Laser alignment check | Laser alignment check at 09:00: offset 0.02 mm; angularity within tolerance. | Laser alignment: offset 0.02 mm; angularity within tolerance. |
| s1-bearing-temperature (R17) | s1-drive-end-bearing-temperature (R17) | Bearing temperature | Drive-end bearing temperature | Drive-end bearing temperature: 42 °C. | Drive-end bearing temperature: 42 °C. |
| s1-spectrum (R18) | s1-vibration-spectrum-check (R18) | Vibration spectrum | Vibration spectrum check | Vibration spectrum: broad-band noise; no peaks at the bearing defect frequencies. | Vibration spectrum: broad-band; no peaks at the bearing defect frequencies. |
| s1-listen (R12) | s1-pump-sound-check (R12) | Listen to the pump | Pump sound check | Standing next to the pump: a crackling noise, like gravel going through the casing, from the suction side. | Pump sound: Before the alignment check, a crackling noise like gravel going through the casing was audible from the suction side. |
| s1-flow (R25) | s2-pump-discharge-flow (R25) | Flow rate | Pump discharge flow | Flow meter on P-101: about 110 m³/h. | P-101 discharge flow: about 110 m³/h. Rated flow was 380 m³/h. |
| s1-operating-conditions (R5) | - | Plant operating conditions | | One filter bed is out for media replacement, so plant demand is low; P-101 has been throttled back for several days. | |
| s2-valve (R21) | s2-discharge-valve-response (R21) | Discharge valve position | Discharge valve response | About 11:00: an operator opened the discharge valve a bit more to top up the clear-well. Drive-end vibration went from about 2.4 to 1.6 mm/s within a minute. | Drive-end vibration: about 2.4 → 1.6 mm/s within a minute of the discharge valve opening further. The operator opened the valve to top up the clear-well. |
| s2-throttle-test (R27) | s2-throttle-test (R27) | Throttle test (vibration at several flow rates) | Throttle test | Vibration recorded at three flow rates, 12:30-14:00: above about 60 % of design flow it fell to 0.9 mm/s. | Throttle test vibration: 0.9 mm/s above about 60 % of design flow (three flow rates, 12:30-14:00). |

## Released texts

8 records are released by both lessons.

| Record | A | B |
| --- | --- | --- |
| R1 | P-101 is one of two raw-water pumps that feed the Riverside water treatment plant from the intake well. | P-101 is one of two raw-water pumps that feed the Riverside water treatment plant from the intake well. |
| R2 | P-101: 75 kW end-suction centrifugal pump on a flexible coupling, rated at 380 m³/h. | P-101 is a 75 kW end-suction centrifugal pump with a flexible coupling and a rated flow of 380 m³/h. |
| R3 | Maintenance history: the coupling on P-101 was replaced on 15 February. | The coupling on P-101 was replaced on 15 February. |
| R4 | Vibration alarm limit on P-101: 2.0 mm/s. | The vibration alarm limit on P-101 is 2.0 mm/s. |
| R6 | The standby pump, P-102, is in the workshop for a mechanical seal repair. P-101 is the only raw-water pump available and cannot be taken out of service. | P-101 had to remain in service. The standby pump, P-102, was in the workshop for a mechanical seal repair. |
| R7 | 1 March, about 02:00 (overnight, a low-demand period): the condition-monitoring system raised a vibration alarm on P-101. | The condition-monitoring system raised a vibration alarm on P-101 at about 02:00 during the overnight low-demand period. |
| R8 | Drive-end bearing vibration velocity: 0.8 mm/s → 2.4 mm/s over about 3 hours before the alarm. | Drive-end bearing vibration velocity: 0.8 mm/s → 2.4 mm/s over about 3 h. |
| R20 | Around 11:00 the team is packing up the alignment kit. | Around 11:00, the team was packing up the alignment kit. |

## Rubrics and hints

### Stage 1

| Field | A | B |
| --- | --- | --- |
| Frame before | Shaft misalignment at the recently replaced coupling, about 70 percent sure. | The technician was about 70 percent sure that shaft misalignment at the recently replaced coupling was causing the vibration. |
| Frame after | Not misalignment. The cause was unknown and still thought of as a mechanical fault, with the bearings the remaining suspect. | Not shaft misalignment; the cause was unknown. The technician still suspected a mechanical fault, with the drive-end bearing the remaining suspect. |
| Behavior change | Stopped working on the coupling and looked for another explanation. | The technician stopped working on the coupling and looked for another explanation. |
| Alternative frames | A failing drive-end bearing or another mechanical fault, once misalignment is ruled out; A process or flow-related cause rather than a mechanical one | Possible drive-end bearing fault, not yet confirmed; Possible recirculation inside the impeller during prolonged low-flow operation |
| Survival question | The alignment check is back. Does your explanation still hold? Say whether you keep it, change it or drop it, and why. | After seeing the Laser alignment check, does your explanation still hold? What about the check makes you keep or revise it? |
| Hint 1 | You have an idea about the cause. Which single measurement on the pump would confirm it or rule it out? | Which single check would best confirm or rule out your explanation? |
| Hint 2 | If your explanation is right, what would you expect that measurement to show? And what would it mean if it showed nothing wrong? | What would you expect that check to show if you were right, and what would it mean for your explanation if it showed nothing wrong? |
| Hint 3 | Look at the laser alignment check that was done at 09:00. | Try the Laser alignment check. |

### Stage 2

| Field | A | B |
| --- | --- | --- |
| Frame before | A mechanical fault, worked through as alignment and then the bearings. | The technician treated the vibration as a mechanical fault, initially suspecting shaft misalignment at the recently replaced coupling with about 70 percent confidence, then considering a failing drive-end bearing. |
| Frame after | A hydraulic problem. The pump was running too far back on its curve, with recirculation inside the impeller. | It was a hydraulic problem. The pump was running too far back on its curve, with recirculation inside the impeller. |
| Behavior change | Stopped the mechanical checks, looked at the flow meter and set up a throttle test to see whether the vibration followed the flow. | The technician stopped the mechanical checks, looked at the flow meter, and set up a throttle test to see whether vibration changed with flow. |
| Alternative frames | Cavitation or another flow-dependent cause in the pump itself; The pump running far from its design flow | A flow-dependent pump problem, with the specific mechanism still unknown; Cavitation as a working hypothesis, given the gravel-like sound |
| Survival question | The vibration changed within a minute of the valve opening. Does your explanation account for that? Does it still hold? | After seeing the Discharge valve response check, does your explanation still hold? What about the check makes you keep or revise it? |
| Hint 1 | So far the checks have been about the machine itself. How was the pump being operated when the alarm came in? There are checks on that you have not asked for yet. | What single check would best confirm or rule out your explanation? |
| Hint 2 | If the cause were purely mechanical, would the vibration change when the flow through the pump changes? What would you expect to see? | What would you expect that check to show if you’re right, and what would it mean for your explanation if it showed nothing wrong? |
| Hint 3 | Look at what happened to the vibration when the operator opened the discharge valve at about 11:00. | Take a look at the Discharge valve response check. |

## Key terms

- In both: recirculation, recirculate, recirculating
- Only in A: pump curve, on its curve, best efficiency point, BEP, operating point, minimum flow, low flow, hydraulic
- Only in B: hydraulic problem, back on its curve, smaller impeller, variable-speed drive, VSD, minimum-flow setpoint
