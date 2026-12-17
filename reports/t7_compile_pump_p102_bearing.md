# Compile report: pump_p102_bearing

Case `pump-p102-bearing`: 16 records, 1 stage(s). Lesson file: `data/lessons/pump_p102_bearing.json`. Version 1, reviewed: false. LLM calls: 3 (llm_calls IDs 1-3).

## For the reviewer

- Stage s1: the frame after names no new explanation (Q27 c): "Not the drive-end bearing; the cause was unknown.". The classifier counts a clear drop of the frame before as reaching it (Q27 b).

## Structural checks

- All pass.

## Similar to held-back records (Q21 b, leak_threshold 0.70)

- None.

## Key terms

- Kept (3): seal rubbing, rubbing, seal gland

## Assignment

| Record | Type | Placement | Stage | Lesson | Why | Content |
| --- | --- | --- | --- | --- | --- | --- |
| R76 | system_context | brief |  | b1 | early system_context | P-102 is the second of the two raw-water pumps that feed the Riverside water tr… |
| R77 | system_context | brief |  | b2 | early system_context | P-102 is the same model as P-101, a 75 kW end-suction centrifugal pump on a fle… |
| R78 | observation | brief |  | b3 | early observation | P-102 came back from the workshop on 14 April after a mechanical seal repair. |
| R79 | observation | brief |  | b4 | early observation | Over the week after it came back, drive-end vibration on P-102 rose from about … |
| R80 | observation | brief |  | b5 | early observation | Operators reported a high-pitched squeal from the drive end of P-102 at start-u… |
| R81 | hypothesis | held | s1 |  | hypothesis | The drive-end bearing had been damaged when the pump was stripped for the seal … |
| R82 | action | held | s1 |  | action | The technician measured the drive-end bearing temperature. |
| R83 | observation | check | s1 | s1-drive-end-bearing-temperature | later observation, available from stage 1 | The drive-end bearing temperature was 41 °C, normal for this pump. |
| R84 | action | held | s1 |  | action | The technician took a vibration spectrum at the drive-end bearing. |
| R85 | observation | check | s1 | s1-drive-end-vibration-spectrum | later observation, available from stage 1 | The spectrum showed no bearing defect frequencies, only a little broad-band noi… |
| R86 | cue | held | s1 |  | cue | The spectrum was clean of bearing defect frequencies. |
| R87 | turning_point | held | s1 |  | turning_point | With the spectrum clean, the bearing idea fell apart, and the technician "had n… |
| R88 | hypothesis | held | s1 |  | hypothesis | The new mechanical seal might be rubbing. |
| R89 | decision | held | s1 |  | decision | The technician had the seal gland checked during a short stop, with P-101 cover… |
| R90 | outcome | closing |  |  | outcome | The seal gland had been over-tightened. Once it was set correctly, the squeal s… |
| R91 | reflection | closing |  |  | reflection | A repair job points at the parts it touched, but test the favourite before repl… |

## Drafts

### Brief

| Item | Record | Text |
| --- | --- | --- |
| b1 | R76 | P-102 is the second of two raw-water pumps that feed the Riverside water treatment plant from the intake well. |
| b2 | R77 | P-102 is the same model as P-101: a 75 kW end-suction centrifugal pump on a flexible coupling, rated at 380 m³/h. Its vibration alarm limit is 2.0 mm/s. |
| b3 | R78 | P-102 returned from the workshop on 14 April after a mechanical seal repair. |
| b4 | R79 | After P-102 returned, the drive-end vibration readings rose (about 0.9 mm/s → 1.8 mm/s over a week). The readings stayed below the alarm limit. |
| b5 | R80 | Operators reported a high-pitched squeal from the drive end of P-102 at start-up. |

### Stage s1 (turning point R87)

| Check | Records | Name | Aliases | Result | Trigger |
| --- | --- | --- | --- | --- | --- |
| s1-drive-end-bearing-temperature | R83 | Drive-end bearing temperature | Bearing temperature; How hot is the drive-end bearing?; Drive-end temperature reading | Drive-end bearing temperature: 41 °C. |  |
| s1-drive-end-vibration-spectrum | R85 | Drive-end vibration spectrum | Bearing vibration spectrum; What frequencies are in the vibration?; Drive-end frequency analysis | Vibration spectrum at the drive-end bearing: no bearing defect frequencies; low broad-band noise. | yes |

- Frame before: The technician was about 80 percent sure the drive-end bearing had been damaged when the pump was stripped for the seal repair.
- Trigger record: R86
- Frame after: Not the drive-end bearing; the cause was unknown. (names a new explanation: no)
- Behavior change: The technician stopped investigating the drive-end bearing and turned to other parts disturbed during the seal repair.
- Acceptable alternative frames: Possible rubbing at the new mechanical seal
- Survival question: Now that you've seen the Drive-end vibration spectrum, does your explanation still hold? What about the check makes you keep or revise it?
- Hint 1: Which single check would best confirm or rule out your explanation?
- Hint 2: What would you expect that check to show if you're right? What would it mean if it showed nothing wrong?
- Hint 3: Request the Drive-end vibration spectrum.
- Held back (7): R81, R82, R84, R86, R87, R88, R89

### Closing

- Outcomes: R90
- Open questions: none
- Reflections: R91
- Excluded (0): none
