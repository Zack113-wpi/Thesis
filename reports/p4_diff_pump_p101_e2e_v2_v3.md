# Lesson diff: pump_p101_e2e and pump_p101_e2e

Case `pump-p101`. A = `pump_p101_e2e` (v2, reviewed: true), B = `pump_p101_e2e` (v3, reviewed: false).

## Placement

64 of 80 records are placed alike (same kind and stage; check and item IDs aside).

| Record | Type | A | B | Content |
| --- | --- | --- | --- | --- |
| R77 | hypothesis | (not used) | s1 held | The drive-end bearing might be going. |
| R78 | observation | (not used) | s1 check s1-drive-end-bearing-temperature | The drive-end bearing temperature was normal at 42 °C. |
| R79 | observation | (not used) | s1 check s1-vibration-spectrum | The spectrum showed broad-band noise, not the bearing defect frequencies. |
| R80 | decision | (not used) | s1 held | The technician did not order a bearing change. |
| R73 | situation | (not used) | excluded | We were packing up the alignment kit. |
| R74 | action | (not used) | excluded | An operator opened the discharge valve a bit more to top up the clear-well. |
| R75 | action | (not used) | excluded | I was still watching the vibration readout when the operator opened the valve. |
| R76 | observation | (not used) | excluded | The vibration readout dropped after the operator opened the discharge valve a bit more. |
| R71 | evidence | (not used) | s1 held | The coupling had been replaced only two weeks before. How recently it had been replaced w… |
| R72 | hypothesis | (not used) | s1 held | Before the laser alignment check, the technician was fairly sure it was alignment, puttin… |
| R24 | system_context | s1 check s1-pump-flow-reading | s1 start s1-1 | One filter bed was out for media replacement. |
| R25 | system_context | s1 check s1-pump-flow-reading | s1 start s1-2 | Plant demand was low because one filter bed was out for media replacement. |
| R26 | system_context | s1 check s1-pump-flow-reading | s1 start s1-3 | P-101 had been throttled back for days because plant demand was low. |
| R18 | observation | s1 held | s1 check s1-throttle-test | Above about 60% of design flow, vibration fell to 0.9 mm/s. |
| R69 | action | (not used) | excluded | An operator opened the discharge valve a bit more to top up the clear-well. |
| R70 | evidence | (not used) | excluded | A misaligned coupling doesn't care how far the valve is open. |

## Stages and triggers

| Stage | Turning point (A / B) | Trigger record (A / B) | Trigger check A | Trigger check B |
| --- | --- | --- | --- | --- |
| 1 | R32 / R32 | R31 / R31 | s1-vibration-after-valve-opening (R47) | s1-vibration-after-valve-opening (R47) |

## Checks

Matched by a shared source record.

| A check | B check | A name | B name | A result | B result |
| --- | --- | --- | --- | --- | --- |
| s1-laser-alignment-check (R14, R15) | s1-laser-alignment-check (R14, R15) | Laser alignment check | Laser alignment check | Laser alignment: The offset was 0.02 mm, and the angularity was within tolerance. | Laser alignment: The offset was 0.02 mm, and angularity was within tolerance. |
| s1-pump-flow-reading (R28, R24, R25, R26) | s1-pump-flow-reading (R28) | Pump flow reading | Pump flow reading | P-101 flow meter: The flow rate was about 110 m³/h. Plant demand was low because one filter bed was out for media replacement, and P-101 had been throttled back for days. | Pump flow: P-101 was delivering about 110 m³/h. |
| s1-vibration-alarm-timing (R54) | s1-vibration-alarm-timing (R54) | Vibration alarm timing | Vibration alarm timing | Vibration alarm timing: The alarm came in at about two in the morning. | Vibration alarm timing: The alarm came in at about two in the morning. |
| s1-vibration-after-valve-opening (R47) | s1-vibration-after-valve-opening (R47) | Vibration after valve opening | Vibration after valve opening | Vibration after the discharge valve was opened a bit more: The readout dropped from about 2.4 mm/s to 1.6 mm/s within a minute while the alignment kit was being packed up. | Vibration after the discharge valve was opened a bit more: The reading dropped from about 2.4 mm/s to 1.6 mm/s within a minute. |
| - | s1-drive-end-bearing-temperature (R78) | | Drive-end bearing temperature | | Drive-end bearing temperature: 42 °C. |
| - | s1-vibration-spectrum (R79) | | Vibration spectrum | | Vibration spectrum: The spectrum showed broad-band noise. |
| - | s1-throttle-test (R18) | | Throttle test | | Vibration by flow rate: Vibration fell to 0.9 mm/s above about 60% of design flow. |

## Released texts

9 records are released by both lessons.

| Record | A | B |
| --- | --- | --- |
| R1 | The case account is from a senior mechanical technician at Riverside water treatment plant. | Site: Riverside water treatment plant. Role: senior mechanical technician. |
| R2 | P-101 is one of two raw-water pumps that feed the plant from the intake well. | P-101 is one of two raw-water pumps that feed the plant from the intake well. |
| R3 | P-101 is a 75 kW end-suction centrifugal pump. | P-101 is a 75 kW end-suction centrifugal pump. |
| R4 | P-101 has a flexible coupling. | P-101 has a flexible coupling. |
| R5 | P-101 is rated at 380 m³/h. | P-101 is rated at 380 m³/h. |
| R6 | The coupling was replaced on 15 February. | The coupling was replaced on 15 February. |
| R7 | The vibration alarm limit is 2.0 mm/s. | The vibration alarm limit is 2.0 mm/s. |
| R8 | Drive-end bearing vibration velocity rose: 0.8 mm/s → 2.4 mm/s over about 3 h. | Drive-end bearing vibration velocity: 0.8 mm/s → 2.4 mm/s over about 3 h. |
| R9 | The condition-monitoring system raised a vibration alarm on P-101 at about 02:00. | The condition-monitoring system raised a vibration alarm on P-101 at about 02:00. |

## Rubrics and hints

### Stage 1

| Field | A | B |
| --- | --- | --- |
| Frame before | I was treating the vibration as a mechanical fault and checking alignment and bearings, initially about 70% sure it was shaft misalignment. | I was treating the vibration as a mechanical fault and working through alignment and the bearings; before the laser check, I was about 70% sure it was alignment. |
| Frame after | I saw it as the pump running too far back on its curve, with recirculation inside the impeller. | I saw the vibration as coming from the pump running too far back on its curve, with recirculation inside the impeller. |
| Behavior change | Instead of doing more mechanical checks, I set up the throttle test to see whether the vibration followed the flow. | Instead of doing more mechanical checks, I set up a throttle test at three flow rates to see whether the vibration followed the flow. |
| Alternative frames | Flow-dependent hydraulic vibration, with the exact mechanism still unknown; Unsteady hydraulic forces from operating far below the pump’s design capacity; A mechanical issue may contribute, but it doesn’t explain the vibration on its own | Flow-dependent hydraulic vibration, with the exact mechanism still unknown; A mechanical issue whose vibration changes with pump load, rather than a fixed alignment fault alone |
| Survival question | After seeing the Vibration after valve opening check, does your explanation still hold? Why or why not? | Now that you’ve seen Vibration after valve opening, does your explanation still hold? What would you keep or revise? |
| Hint 1 | Which single check would best confirm or rule out your explanation? | Which single check would best confirm or rule out your explanation? |
| Hint 2 | What would you expect that check to show if you’re right, and what would it mean if it showed nothing wrong? | What would you expect that check to show if you’re right, and what would it mean if it showed nothing wrong? |
| Hint 3 | Look at the Vibration after valve opening check. | Take a look at the check called Vibration after valve opening. |

## Key terms

- In both: recirculation, recirculate, recirculating, recirculated, minimum-flow setpoint, smaller impeller, variable-speed drive, VSD
- Only in A: low flow, back on its curve, minimum flow
- Only in B: low-flow operation
