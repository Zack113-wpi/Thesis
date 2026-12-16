# Lesson diff: pump_p101_handbuilt and pump_p101

Case `pump-p101`. A = `pump_p101_handbuilt` (v1, reviewed: false), B = `pump_p101` (v1, reviewed: false).

## Placement

54 of 59 records are placed alike (same kind and stage; check and item IDs aside).

| Record | Type | A | B | Content |
| --- | --- | --- | --- | --- |
| R24 | observation | s1 held | s1 check s1-discharge-valve-vibration-check | The expert was still watching the vibration readout and saw it drop after the operator op… |
| R18 | observation | s1 held | s1 check s1-throttle-test | Above about 60 % of design flow, vibration fell to 0.9 mm/s. |
| R31 | observation | s1 check s1-operating-conditions | excluded | The vibration alarm had occurred during the overnight low-demand period. |
| R35 | situation | brief b8 | s1 start s1-1 | The standby pump, P-102, was in the workshop for a mechanical seal repair. |
| R36 | system_context | brief b9 | s1 start s1-2 | P-101 was the only raw-water pump available. |

## Stages and triggers

| Stage | Turning point (A / B) | Trigger record (A / B) | Trigger check A | Trigger check B |
| --- | --- | --- | --- | --- |
| 1 | R40 / R40 | R16 / R16 | s1-alignment (R14, R15) | s1-laser-alignment-check (R14, R15) |

## Checks

Matched by a shared source record.

| A check | B check | A name | B name | A result | B result |
| --- | --- | --- | --- | --- | --- |
| s1-alignment (R14, R15) | s1-laser-alignment-check (R14, R15) | Laser alignment check | Laser alignment check | Laser alignment check: offset 0.02 mm; angularity within tolerance. | Laser alignment: The offset was 0.02 mm. The angularity was within tolerance. |
| s1-listen (R57) | s1-pump-sound-check (R57) | Listen to the pump | Pump sound check | Standing next to the pump: a crackling noise from the suction side, like gravel going through the casing. | Pump sound: A crackling noise came from the suction side, like gravel going through the casing. |
| s1-operating-conditions (R31) | - | Plant operating conditions | | The vibration alarm came during the overnight low-demand period. | |
| - | s1-discharge-valve-vibration-check (R24) | | Discharge valve vibration check | | Vibration after the discharge valve was opened further: about 2.4 mm/s -> 1.6 mm/s within a minute. |
| - | s1-throttle-test (R18) | | Throttle test | | Vibration during the throttle test: 0.9 mm/s above about 60 % of design flow. |

## Released texts

12 records are released by both lessons.

| Record | A | B |
| --- | --- | --- |
| R1 | The account is from a senior mechanical technician at the Riverside water treatment plant. | The account is from a senior mechanical technician at Riverside water treatment plant. |
| R2 | P-101 is one of two raw-water pumps that feed the plant from the intake well. | P-101 is one of two raw-water pumps that feed the plant from the intake well. |
| R3 | P-101 is a 75 kW end-suction centrifugal pump. | P-101 is a 75 kW end-suction centrifugal pump. |
| R4 | P-101 is on a flexible coupling. | P-101 is on a flexible coupling. |
| R5 | P-101 is rated at 380 m³/h. | P-101 is rated at 380 m³/h. |
| R6 | The coupling was replaced on 15 February. | The coupling was replaced on 15 February. |
| R7 | The vibration alarm limit is 2.0 mm/s. | The vibration alarm limit is 2.0 mm/s. |
| R37 | P-101 couldn't be taken out of service, so anything that needed a shutdown was out. | P-101 could not be taken out of service. Checks requiring a shutdown were not available. |
| R8 | Velocity at the drive-end bearing rose from 0.8 mm/s to 2.4 mm/s over about three hours. | Drive-end bearing vibration velocity: 0.8 mm/s -> 2.4 mm/s over about three hours. |
| R9 | The condition-monitoring system raised a vibration alarm on P-101 at about 02:00. | The condition-monitoring system raised a vibration alarm on P-101 at about 02:00. |
| R35 | The standby pump, P-102, was in the workshop for a mechanical seal repair. | The standby pump, P-102, was in the workshop for a mechanical seal repair. |
| R36 | P-101 was the only raw-water pump available. | P-101 was the only raw-water pump available. |

## Rubrics and hints

### Stage 1

| Field | A | B |
| --- | --- | --- |
| Frame before | Shaft misalignment at the recently replaced coupling, fairly sure (about 70 percent). | The technician was fairly sure shaft misalignment was causing the vibration—“maybe 70 percent.” |
| Frame after | Not misalignment; for a while the technician wasn't sure of anything. | Not shaft misalignment; the cause was unknown. |
| Behavior change | Stopped treating the coupling as the cause and looked for other clues. | After an operator opened the discharge valve and the vibration dropped, the team shifted to testing how vibration changed with flow, recording it at three different flow rates. |
| Alternative frames | Another mechanical fault, once misalignment is ruled out; A process or flow-related cause rather than a mechanical one | Vibration from operating the pump at too low a flow; Possible cavitation, suggested by the gravel-like suction-side noise |
| Survival question | The alignment check is back. Does your explanation still hold? Say whether you keep it, change it or drop it, and why. | After seeing the Laser alignment check, does your explanation still hold? What about the check makes you keep or revise it? |
| Hint 1 | You have an idea about the cause. Which single measurement on the pump would confirm it or rule it out? | Which single check would best confirm or rule out your explanation? |
| Hint 2 | If your explanation is right, what would you expect that measurement to show? And what would it mean if it showed nothing wrong? | What would you expect that check to show if you're right, and what would it mean if it showed nothing wrong? |
| Hint 3 | Look at the laser alignment check. | Try the Laser alignment check. |

## Key terms

- In both: recirculation, recirculate, variable-speed drive
- Only in A: recirculating, pump curve, on its curve, best efficiency point, BEP, operating point, minimum flow, low flow, hydraulic, throttle, throttled, impeller
- Only in B: low-flow operation, cavitation, cavitate, cavitating, vapor bubble, bubble collapse, recirculated, minimum-flow setpoint, minimum-flow bypass, smaller impeller, impeller trim, VSD, variable-frequency drive, VFD
