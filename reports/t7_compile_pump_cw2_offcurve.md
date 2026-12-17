# Compile report: pump_cw2_offcurve

Case `pump-cw2-offcurve`: 19 records, 1 stage(s). Lesson file: `data/lessons/pump_cw2_offcurve.json`. Version 1, reviewed: false. LLM calls: 3 (llm_calls IDs 1-3).

## For the reviewer

- Nothing flagged.

## Structural checks

- All pass.

## Similar to held-back records (Q21 b, leak_threshold 0.70)

Each sentence below is shown before its stage's reveal and is at least this similar to a held-back record of that stage or a later one (an action that names a check is not counted). Reword it, or accept it.

| Where | Sentence | Held-back record | Score |
| --- | --- | --- | ---: |
| brief b4 | In late August, a contractor changed the chilled-water controls as part of an energy-saving effort. | R106: The contractor's energy-saving work had closed the chilled-water bypass valve t… | 0.73 |

## Key terms

- Kept (14): hydraulic problem, low-flow operation, low flow, too little flow, too far back, back on its curve, minimum flow, closed bypass valve, bypass closure, minimum-flow bypass, reopen the bypass, bypass valve reopened, variable-speed drive, VSD

## Assignment

| Record | Type | Placement | Stage | Lesson | Why | Content |
| --- | --- | --- | --- | --- | --- | --- |
| R92 | system_context | brief |  | b1 | early system_context | CW-2 is one of two chilled-water pumps serving Harbour House, a nine-storey off… |
| R93 | system_context | brief |  | b2 | early system_context | CW-2 is a 30 kW fixed-speed end-suction centrifugal pump, rated at 150 m³/h. Th… |
| R94 | system_context | brief |  | b3 | early system_context | The vibration alarm limit on CW-2 is 2.8 mm/s. |
| R95 | observation | brief |  | b4 | early observation | In late August a contractor made energy-saving changes to the chilled-water con… |
| R96 | observation | brief |  | b5 | early observation | From the first week of September, CW-2 raised vibration alarms most nights betw… |
| R97 | observation | brief |  | b6 | early observation | The night security guard reported a rumbling noise from the plant room. |
| R98 | hypothesis | held | s1 |  | hypothesis | The bearings were worn. CW-2 was twelve years old and had never had its bearing… |
| R99 | action | held | s1 |  | action | During a night alarm the technician checked the bearing temperatures. |
| R100 | observation | check | s1 | s1-bearing-temperature-check | later observation, available from stage 1 | The bearing temperatures were 38 °C at both ends, normal for this pump. |
| R101 | action | held | s1 |  | action | The technician pulled two weeks of building management system trends for the vi… |
| R102 | observation | check | s1 | s1-vibration-and-demand-trends | later observation, available from stage 1 | The vibration rose each evening as the building's chilled-water demand fell and… |
| R103 | cue | held | s1 |  | cue | The vibration followed the building's demand: "Worn bearings don't care how man… |
| R104 | turning_point | held | s1 |  | turning_point | Seeing the vibration follow the building's demand, the technician stopped treat… |
| R105 | hypothesis | held | s1 |  | hypothesis | At night, with most of the control valves shut, the pump had too little flow th… |
| R106 | evidence | held | s1 |  | evidence | The contractor's energy-saving work had closed the chilled-water bypass valve t… |
| R107 | decision | held | s1 |  | decision | The technician had the bypass valve reopened partway, to keep about 30 % of des… |
| R108 | alternative | held | s1 |  | alternative | Fit a variable-speed drive, so the pump slows down at low demand. |
| R109 | outcome | closing |  |  | outcome | The night alarms stopped, and the vibration has stayed under 1.5 mm/s at night … |
| R110 | reflection | closing |  |  | reflection | When vibration comes and goes with the load, look at where the pump runs on its… |

## Drafts

### Brief

| Item | Record | Text |
| --- | --- | --- |
| b1 | R92 | CW-2 is one of two chilled-water pumps serving Harbour House, a nine-storey office building. |
| b2 | R93 | CW-2 is a 30 kW fixed-speed end-suction centrifugal pump rated at 150 m³/h. The air-handling units' control valves throttle chilled-water flow to match building demand. |
| b3 | R94 | The vibration alarm limit on CW-2 is 2.8 mm/s. |
| b4 | R95 | In late August, a contractor changed the chilled-water controls as part of an energy-saving effort. |
| b5 | R96 | From the first week of September, CW-2's vibration alarm pattern was: alarms most nights, about 00:30-05:00, cleared by morning. |
| b6 | R97 | The night security guard reported a rumbling noise from the plant room. |

### Stage s1 (turning point R104)

| Check | Records | Name | Aliases | Result | Trigger |
| --- | --- | --- | --- | --- | --- |
| s1-bearing-temperature-check | R100 | Bearing temperature check | Bearing temperatures; Temperature at each pump end; How warm were the bearings during the alarm? | Bearing temperatures during a night alarm: 38 °C at both ends. |  |
| s1-vibration-and-demand-trends | R102 | Vibration and demand trends | BMS trend review; Two-week vibration and load history; Can I see vibration alongside chilled-water demand? | Two-week BMS trends for vibration and chilled-water demand: vibration high whenever demand under about 30 % of design; normal above. Vibration rose each evening as demand fell and dropped each morning as demand rose. | yes |

- Frame before: The technician suspected worn bearings in the twelve-year-old pump.
- Trigger record: R103
- Frame after: It was a hydraulic problem. At night, with most of the control valves shut, the pump was running too far back on its curve. (names a new explanation: yes)
- Behavior change: The technician stopped looking at the bearings and investigated what had changed in the chilled-water flow.
- Acceptable alternative frames: A recent controls change reduced overnight circulation through the pump.; The fixed-speed pump was mismatched to the building’s overnight demand.
- Survival question: After seeing the Vibration and demand trends, does your explanation still hold? What in the check makes you keep or revise it?
- Hint 1: Which single check would best confirm or rule out your explanation?
- Hint 2: What would you expect that check to show if your explanation is right, and what would it mean if the check showed nothing wrong?
- Hint 3: Take a look at the Vibration and demand trends check.
- Held back (9): R98, R99, R101, R103, R104, R105, R106, R107, R108

### Closing

- Outcomes: R109
- Open questions: none
- Reflections: R110
- Excluded (0): none
