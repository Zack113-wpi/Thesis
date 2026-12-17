# Compile report: pump_b7_misalignment

Case `pump-b7-misalignment`: 23 records, 1 stage(s). Lesson file: `data/lessons/pump_b7_misalignment.json`. Version 1, reviewed: false. LLM calls: 3 (llm_calls IDs 1-3).

**Edited by hand after this compile:** the key terms "bearing replacement", "replace the bearing" and "change the bearing" were removed from the lesson file. They name the fix for the starting explanation, which key terms leave out. The list under "Key terms" below is the compiler's output, before that edit. See `reports/t7_2026-12-17.md`.

## For the reviewer

- Nothing flagged.

## Structural checks

- All pass.

## Similar to held-back records (Q21 b, leak_threshold 0.70)

Each sentence below is shown before its stage's reveal and is at least this similar to a held-back record of that stage or a later one (an action that names a check is not counted). Reword it, or accept it.

| Where | Sentence | Held-back record | Score |
| --- | --- | --- | ---: |
| brief b6 | Drive-end bearing vibration velocity: about 1.1 mm/s before the motor job → 3.1 mm/s. | R55: Drive-end vibration under 1.5 mm/s and the bearing back near 45 °C after a day. | 0.76 |
| check s1-drive-end-bearing-temperature name | Drive-end bearing temperature | R55: Drive-end vibration under 1.5 mm/s and the bearing back near 45 °C after a day. | 0.76 |
| check s1-drive-end-bearing-temperature result | Drive-end bearing temperature: 61 °C (usually about 45 °C). | R55: Drive-end vibration under 1.5 mm/s and the bearing back near 45 °C after a day. | 0.76 |

## Key terms

- Kept (13): misalignment, misaligned, out of line, parallel misalignment, bearing load, bearing loading, loading the drive-end bearing, realign, realigned, realignment, bearing replacement, replace the bearing, change the bearing

## Assignment

| Record | Type | Placement | Stage | Lesson | Why | Content |
| --- | --- | --- | --- | --- | --- | --- |
| R36 | system_context | brief |  | b1 | early system_context | B-7 is one of three booster pumps at the Hillside pumping station, lifting trea… |
| R37 | system_context | brief |  | b2 | early system_context | B-7 is a 55 kW end-suction centrifugal pump on a flexible coupling, rated at 22… |
| R38 | system_context | brief |  | b3 | early system_context | The vibration alarm limit on B-7 is 2.5 mm/s. |
| R39 | observation | brief |  | b4 | early observation | The motor on B-7 was replaced after a winding fault on 3 May, and the coupling … |
| R40 | observation | brief |  | b5 | early observation | The condition-monitoring system raised a vibration alarm on B-7 at about 06:40. |
| R41 | observation | brief |  | b6 | early observation | Velocity at the drive-end bearing had gone from about 1.1 mm/s before the motor… |
| R42 | observation | brief |  | b7 | early observation | There was a low, rhythmic growl from the drive end of the pump. |
| R43 | hypothesis | held | s1 |  | hypothesis | The drive-end bearing was worn. It was six years old and the growl sounded like… |
| R44 | hypothesis | held | s1 |  | hypothesis | The new motor might be out of balance. |
| R45 | action | held | s1 |  | action | The technician checked the drive-end bearing temperature with an infrared gun. |
| R46 | observation | check | s1 | s1-drive-end-bearing-temperature | later observation, available from stage 1 | The drive-end bearing was at 61 °C, where it usually runs at about 45 °C. |
| R47 | action | held | s1 |  | action | The technician checked the discharge flow and the discharge valve position. |
| R48 | observation | check | s1 | s1-discharge-flow-and-valve-position | later observation, available from stage 1 | B-7 was putting out about 210 m³/h with the discharge valve fully open, close t… |
| R49 | action | held | s1 |  | action | Before ordering a bearing, and because the coupling had been refitted with the … |
| R50 | observation | check | s1 | s1-laser-alignment-check | later observation, available from stage 1 | The laser alignment check found a parallel offset of 0.42 mm, against a toleran… |
| R51 | cue | held | s1 |  | cue | The alignment was well out of tolerance. |
| R52 | turning_point | held | s1 |  | turning_point | When the alignment came back well out of tolerance, the technician stopped trea… |
| R53 | hypothesis | held | s1 |  | hypothesis | The motor had gone back on out of line when it was replaced, and the misalignme… |
| R54 | decision | held | s1 |  | decision | The technician had the motor realigned to within 0.03 mm and kept the bearing i… |
| R55 | resolution_criterion | held | s1 |  | resolution_criterion | Drive-end vibration under 1.5 mm/s and the bearing back near 45 °C after a day. |
| R56 | outcome | closing |  |  | outcome | Within a day the vibration was down to 1.0 mm/s and the bearing had cooled to 4… |
| R57 | reflection | closing |  |  | reflection | After a motor or coupling job, check the alignment first, even when the noise s… |
| R58 | reflection | closing |  |  | reflection | A warm bearing can be the victim, not the cause. |

## Drafts

### Brief

| Item | Record | Text |
| --- | --- | --- |
| b1 | R36 | B-7 is one of three booster pumps at the Hillside pumping station. It lifts treated water to the hill reservoir. |
| b2 | R37 | B-7 is a 55 kW end-suction centrifugal pump on a flexible coupling, rated at 220 m³/h. |
| b3 | R38 | The vibration alarm limit on B-7 is 2.5 mm/s. |
| b4 | R39 | The B-7 motor was replaced after a winding fault on 3 May. The coupling was refitted at the same time. |
| b5 | R40 | The condition-monitoring system raised a vibration alarm on B-7 at about 06:40. |
| b6 | R41 | Drive-end bearing vibration velocity: about 1.1 mm/s before the motor job → 3.1 mm/s. |
| b7 | R42 | A low, rhythmic growl came from the drive end of the pump. |

### Stage s1 (turning point R52)

| Check | Records | Name | Aliases | Result | Trigger |
| --- | --- | --- | --- | --- | --- |
| s1-drive-end-bearing-temperature | R46 | Drive-end bearing temperature | Bearing temperature; Infrared temperature check; What is the temperature at the drive-end bearing? | Drive-end bearing temperature: 61 °C (usually about 45 °C). |  |
| s1-discharge-flow-and-valve-position | R48 | Discharge flow and valve position | Discharge conditions; Pump output and valve setting; What's the discharge flow and how far open is the valve? | Discharge flow and valve position: about 210 m³/h; discharge valve fully open. |  |
| s1-laser-alignment-check | R50 | Laser alignment check | Coupling alignment; Pump and motor alignment; What's the offset at the coupling? | Laser alignment check: parallel offset 0.42 mm (tolerance 0.05 mm). | yes |

- Frame before: The technician was about 60 percent sure the drive-end bearing was worn.
- Trigger record: R51
- Frame after: The motor replacement had left the motor misaligned. The warm bearing and the growl were effects of the misalignment, not signs that the bearing was the original cause. (names a new explanation: yes)
- Behavior change: The technician had the motor realigned to within 0.03 mm and kept the bearing in service under watch instead of ordering a bearing change.
- Acceptable alternative frames: Coupling refit fault, with the exact installation error still unknown; Motor installation fault as the leading explanation, with motor imbalance still a possible contributor; Coupling offset as the likely source of the new symptoms, with pre-existing bearing wear still possible
- Survival question: After seeing the Laser alignment check, does your explanation still hold? What about the check makes you keep or revise it?
- Hint 1: Which single check would best confirm or rule out your explanation?
- Hint 2: What would you expect that check to show if you’re right, and what would it mean if it showed nothing wrong?
- Hint 3: Ask for the Laser alignment check.
- Held back (10): R43, R44, R45, R47, R49, R51, R52, R53, R54, R55

### Closing

- Outcomes: R56
- Open questions: none
- Reflections: R57, R58
- Excluded (0): none
