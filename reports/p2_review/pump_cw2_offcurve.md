# Review sheet: pump_cw2_offcurve v1

- Lesson file `data/lessons/pump_cw2_offcurve.json` (NOT reviewed); case `pump-cw2-offcurve`, read from `data/db/t7_capture.db` (19 records).
- 1 stage(s), 2 checks, 6 brief items, 0 records excluded.
- Compile report: `reports/t7_compile_pump_cw2_offcurve.md` (its "For the reviewer" flags, including the LLM's choices and the similarity hits, are not repeated here).

## Checks before approval

**Structural checks:** all pass.

**Released context from the same answer as a later check (P2):** none.

**Checks from after the turning point:** none.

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
| b1 | CW-2 is one of two chilled-water pumps serving Harbour House, a nine-storey office building. | R92 | document I5 |
| b2 | CW-2 is a 30 kW fixed-speed end-suction centrifugal pump rated at 150 m³/h. The air-handling units' control valves throttle chilled-water flow to match building demand. | R93 | document I5 |
| b3 | The vibration alarm limit on CW-2 is 2.8 mm/s. | R94 | document I5 |
| b4 | In late August, a contractor changed the chilled-water controls as part of an energy-saving effort. | R95 | document I5 |
| b5 | From the first week of September, CW-2's vibration alarm pattern was: alarms most nights, about 00:30-05:00, cleared by morning. | R96 | document I5 |
| b6 | The night security guard reported a rumbling noise from the plant room. | R97 | document I5 |

## Stage s1

- **Turning point:** R104 (turning_point, document I5): "Seeing the vibration follow the building's demand, the technician stopped treating it as worn bearings and saw the pump running too far back on its curve at night."
- **Frame before:** The technician suspected worn bearings in the twelve-year-old pump.
- **Trigger:** R103 (cue, document I5): "The vibration followed the building's demand: "Worn bearings don't care how many offices are empty.""
- **Frame after:** It was a hydraulic problem. At night, with most of the control valves shut, the pump was running too far back on its curve.
- **Behaviour change:** The technician stopped looking at the bearings and investigated what had changed in the chilled-water flow.
- **Acceptable alternative frames:** A recent controls change reduced overnight circulation through the pump.; The fixed-speed pump was mismatched to the building’s overnight demand.
- **Survival question:** After seeing the Vibration and demand trends, does your explanation still hold? What in the check makes you keep or revise it?

**Released at the stage start:**

None.

**Checks the novice can ask for:**

| Check | Name the novice sees (aliases) | Result text | Records | Trigger |
| --- | --- | --- | --- | --- |
| s1-bearing-temperature-check | **Bearing temperature check**(Bearing temperatures, Temperature at each pump end, How warm were the bearings during the alarm?) | Bearing temperatures during a night alarm: 38 °C at both ends. | R100 (document I5) |  |
| s1-vibration-and-demand-trends | **Vibration and demand trends**(BMS trend review, Two-week vibration and load history, Can I see vibration alongside chilled-water demand?) | Two-week BMS trends for vibration and chilled-water demand: vibration high whenever demand under about 30 % of design; normal above. Vibration rose each evening as demand fell and dropped each morning as demand rose. | R102 (document I5) | yes |

**Hints:**
1. Which single check would best confirm or rule out your explanation?
2. What would you expect that check to show if your explanation is right, and what would it mean if the check showed nothing wrong?
3. Take a look at the Vibration and demand trends check.

**Held back until the reveal:** 9 records: R98, R99, R101, R103, R104, R105, R106, R107, R108.

## Closing and exclusions

- Closing: outcomes R109; open questions none; reflections R110.
- Key terms (kept out of everything the novice sees before a reveal): hydraulic problem, low-flow operation, low flow, too little flow, too far back, back on its curve, minimum flow, closed bypass valve, bypass closure, minimum-flow bypass, reopen the bypass, bypass valve reopened, variable-speed drive, VSD.

When it reads right: `tutor lesson approve data/lessons/pump_cw2_offcurve.json --capture-db data/db/t7_capture.db`.
