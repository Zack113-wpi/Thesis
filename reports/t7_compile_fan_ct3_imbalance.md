# Compile report: fan_ct3_imbalance

Case `fan-ct3-imbalance`: 17 records, 1 stage(s). Lesson file: `data/lessons/fan_ct3_imbalance.json`. Version 1, reviewed: false. LLM calls: 3 (llm_calls IDs 1-3).

## For the reviewer

- Stage s1: the frame after names no new explanation (Q27 c): "Not imbalance; the cause was unknown.". The classifier counts a clear drop of the frame before as reaching it (Q27 b).

## Structural checks

- All pass.

## Similar to held-back records (Q21 b, leak_threshold 0.70)

- None.

## Key terms

- Kept (5): loose mounting, knocked loose, mounting check, re-torque, re-torqued

## Assignment

| Record | Type | Placement | Stage | Lesson | Why | Content |
| --- | --- | --- | --- | --- | --- | --- |
| R59 | system_context | brief |  | b1 | early system_context | CT-3 is one of four induced-draught fans on the cooling tower at the Eastfield … |
| R60 | system_context | brief |  | b2 | early system_context | CT-3 has a six-blade, 7 m fan driven through a right-angle gearbox by a 90 kW m… |
| R61 | constraint | brief |  | b3 | early constraint | The tower can only lose one fan for a few hours at a time in summer, and any wo… |
| R62 | observation | brief |  | b4 | early observation | Two damaged blades on CT-3 were replaced on 5 June. |
| R63 | observation | brief |  | b5 | early observation | The next morning, vibration on the CT-3 gearbox had gone from about 2.0 to 5.5 … |
| R64 | hypothesis | held | s1 |  | hypothesis | The new blades had left the fan out of balance. The technician was "maybe 75 pe… |
| R65 | hypothesis | held | s1 |  | hypothesis | The gearbox bearings might be worn. |
| R66 | action | held | s1 |  | action | During a short stop the technician had the blade pitch angles measured. |
| R67 | observation | check | s1 | s1-blade-pitch-check | later observation, available from stage 1 | All six blade pitch angles were within half a degree of each other. |
| R68 | action | held | s1 |  | action | The technician ran a field balance check on the fan with a phase reference. |
| R69 | observation | check | s1 | s1-field-balance-check | later observation, available from stage 1 | The residual imbalance was within the balance grade for the fan, and the once-p… |
| R70 | cue | held | s1 |  | cue | The balance check came back within grade. |
| R71 | turning_point | held | s1 |  | turning_point | After the balance check came back within grade, the technician dropped imbalanc… |
| R72 | hypothesis | held | s1 |  | hypothesis | Something in the structure or mounting might have been knocked loose while the … |
| R73 | decision | held | s1 |  | decision | At the next stop the technician had the gearbox and motor mounting checked and … |
| R74 | outcome | closing |  |  | outcome | Two gearbox base bolts were found loose. After re-torquing, the vibration fell … |
| R75 | reflection | closing |  |  | reflection | When the check of the favourite cause comes back clean, drop it and look wider … |

## Drafts

### Brief

| Item | Record | Text |
| --- | --- | --- |
| b1 | R59 | CT-3 is one of four induced-draught fans on the cooling tower at the Eastfield chemical plant. |
| b2 | R60 | CT-3 has a six-blade, 7 m fan driven through a right-angle gearbox by a 90 kW motor. |
| b3 | R61 | In summer, the tower can lose only one fan for a few hours at a time. Fan deck work requires the fan to be stopped and locked out. |
| b4 | R62 | Two damaged blades on CT-3 were replaced on 5 June. |
| b5 | R63 | The next morning, CT-3 gearbox vibration was recorded as about 2.0 mm/s → 5.5 mm/s (alarm limit 4.5 mm/s). |

### Stage s1 (turning point R71)

| Check | Records | Name | Aliases | Result | Trigger |
| --- | --- | --- | --- | --- | --- |
| s1-blade-pitch-check | R67 | Blade pitch check | Blade angle measurements; Compare the blade angles; How do the blade pitches compare? | Blade pitch angles measured during a short stop: all six within 0.5° of each other. |  |
| s1-field-balance-check | R69 | Field balance check | Fan balance test; Residual imbalance reading; What does the balance check show? | Fan balance checked with a phase reference: within balance grade; once-per-revolution component about 0.6 mm/s. | yes |

- Frame before: The technician was about 75 percent sure the two new blades had left the fan out of balance.
- Trigger record: R70
- Frame after: Not imbalance; the cause was unknown. (names a new explanation: no)
- Behavior change: The technician stopped investigating the blades and turned to the structure and mounting. At the next stop, the technician had the gearbox and motor mounting checked and every base bolt re-torqued.
- Acceptable alternative frames: Worn gearbox bearings; Something in the structure or mounting disturbed during the blade replacement
- Survival question: Now that you’ve seen the Field balance check, does your explanation still hold? What in the check informs your decision?
- Hint 1: Which single check would best confirm or rule out your explanation?
- Hint 2: What would you expect that check to show if you’re right, and what would it mean for your explanation if it showed nothing wrong?
- Hint 3: Consider the Field balance check.
- Held back (8): R64, R65, R66, R68, R70, R71, R72, R73

### Closing

- Outcomes: R74
- Open questions: none
- Reflections: R75
- Excluded (0): none
