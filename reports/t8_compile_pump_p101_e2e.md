# Compile report: pump_p101_e2e

> **T8 end-to-end run, copied from the run folder** (`data/db/e2e/pump_low_flow_20261217T031116/`, not in git; the case export and the lesson are kept in `data/cases/pump_low_flow/t8_e2e/`). See `reports/t8_2026-12-17.md` §4. The four "adds something" flags are false: each note says the record adds *no* detail. The flag's pattern is fixed since this compile.

Case `pump-p101`: 68 records, 1 stage(s). Lesson file: `data/db/e2e/pump_low_flow_20261217T031116/pump_p101_e2e.json`. Version 1, reviewed: false. LLM calls: 3 (llm_calls IDs 1-3).

## For the reviewer

- Stage s1: no check is linked to the trigger cue R31; the LLM chose s1-vibration-after-valve-opening (R31 identifies the valve adjustment as the turning point, and this check captures the immediate drop in vibration that prompted the shift before the throttle test.). The structural check fails until a linked check is the trigger.
- Check s1-vibration-after-valve-opening (R47) comes after turning point R32 in the case, but the novice can ask for it before stage s1's turning point. Hold it back if it gives the turning point away.
- R50 excluded, but the pair checker's note says it adds something: restates R47 (pair checker: Both describe the valve being opened further while packing up the alignment kit around 11:00; the new record adds no detail.) (Q20: move the detail into the released text of the record it restates, if it matters)
- R53 excluded, but the pair checker's note says it adds something: restates R8 (pair checker: Both report the drive-end bearing velocity rising from 0.8 to 2.4 mm/s over about three hours; the new record adds no detail.) (Q20: move the detail into the released text of the record it restates, if it matters)
- R41 excluded, but the pair checker's note says it adds something: restates R35 (pair checker: Both say the throttle test was intended to determine whether the vibration followed the flow; the new record adds no detail.) (Q20: move the detail into the released text of the record it restates, if it matters)
- R59 excluded, but the pair checker's note says it adds something: restates R40 (pair checker: Both records say the same control-room actions could be done that afternoon; the new record adds no detail.) (Q20: move the detail into the released text of the record it restates, if it matters)
- Assignment: stage 1: no check of the stage is the trigger cue R31 or linked to it

## Structural checks

- [trigger_mismatch] stage s1 · check s1-vibration-after-valve-opening: the trigger check's record R47 is neither the trigger cue R31 nor linked to it

## Similar to held-back records (Q21 b, leak_threshold 0.70)

Each sentence below is shown before its stage's reveal and is at least this similar to a held-back record of that stage or a later one (an action that names a check is not counted). Reword it, or accept it.

| Where | Sentence | Held-back record | Score |
| --- | --- | --- | ---: |
| brief b5 | P-101 is rated at 380 m³/h. | R29: The technician noticed that P-101 was putting out under a third of its 380 m³/h… | 0.78 |
| brief b7 | The vibration alarm limit is 2.0 mm/s. | R43: Vibration had to stay below 1.5 mm/s for a full 24 hours, including the overnig… | 0.70 |
| check s1-laser-alignment-check name | Laser alignment check | R16: The technician concluded that alignment was fine based on the offset and angula… | 0.72 |
| check s1-laser-alignment-check result | Laser alignment: The offset was 0.02 mm, and the angularity was within tolerance. | R16: The technician concluded that alignment was fine based on the offset and angula… | 0.80 |
| check s1-throttle-test result | Vibration during the throttle test: The reading fell to 0.9 mm/s above about 60% of design flow. | R35: I chose the throttle test to see whether the vibration followed the flow. | 0.75 |
| check s1-throttle-test result | Vibration during the throttle test: The reading fell to 0.9 mm/s above about 60% of design flow. | R32: I stopped treating the vibration as a mechanical fault and started looking at w… | 0.73 |
| check s1-throttle-test result | Vibration during the throttle test: The reading fell to 0.9 mm/s above about 60% of design flow. | R21: Vibration stayed below 1.0 mm/s after the minimum-flow setpoint change. | 0.71 |

## Key terms

- Kept (11): low flow, back on its curve, recirculation, recirculate, recirculating, recirculated, minimum flow, minimum-flow setpoint, smaller impeller, variable-speed drive, VSD

## Assignment

| Record | Type | Placement | Stage | Lesson | Why | Content |
| --- | --- | --- | --- | --- | --- | --- |
| R1 | situation | brief |  | b1 | early situation | The account is by a senior mechanical technician at Riverside water treatment p… |
| R2 | system_context | brief |  | b2 | early system_context | P-101 is one of the two raw-water pumps that feed the plant from the intake wel… |
| R3 | system_context | brief |  | b3 | early system_context | P-101 is a 75 kW end-suction centrifugal pump. |
| R4 | system_context | brief |  | b4 | early system_context | P-101 is on a flexible coupling. |
| R5 | system_context | brief |  | b5 | early system_context | P-101 is rated at 380 m³/h. |
| R6 | system_context | brief |  | b6 | early system_context | The coupling was replaced on 15 February. |
| R7 | system_context | brief |  | b7 | early system_context | The vibration alarm limit is 2.0 mm/s. |
| R43 | resolution_criterion | held | s1 |  | resolution_criterion | Vibration had to stay below 1.5 mm/s for a full 24 hours, including the overnig… |
| R8 | observation | brief |  | b8 | early observation | Vibration velocity at the drive-end bearing rose from 0.8 mm/s to 2.4 mm/s over… |
| R9 | observation | brief |  | b9 | early observation | The condition-monitoring system raised a vibration alarm on P-101 at about 02:0… |
| R10 | cue | held | s1 |  | cue | The technician considered that the coupling had just been replaced. |
| R11 | hypothesis | held | s1 |  | hypothesis | The technician suspected shaft misalignment because the coupling had just been … |
| R12 | action | held | s1 |  | action | The technician asked for a laser alignment check on coming in at 07:00. |
| R63 | cue | held | s1 |  | cue | The coupling had been replaced only two weeks before, which prompted the team t… |
| R64 | hypothesis | held | s1 |  | hypothesis | The technician was fairly sure it was alignment, putting their confidence at ma… |
| R65 | reflection | closing |  |  | reflection | After the alignment came back fine, the technician wasn't sure of anything for … |
| R13 | action | held | s1 |  | action | The team performed the laser alignment check. |
| R14 | observation | check | s1 | s1-laser-alignment-check | later observation, available from stage 1 | The laser alignment check showed an offset of 0.02 mm. |
| R15 | observation | check | s1 | s1-laser-alignment-check | later observation, available from stage 1 | The angularity was within tolerance. |
| R16 | evidence | held | s1 |  | evidence | The technician concluded that alignment was fine based on the offset and angula… |
| R24 | system_context | start | s1 | s1-1 | later system_context | One filter bed was out for media replacement. |
| R25 | system_context | start | s1 | s1-2 | later system_context | Plant demand was low because one filter bed was out for media replacement. |
| R26 | system_context | start | s1 | s1-3 | later system_context | P-101 had been throttled back for days because plant demand was low. |
| R50 | situation | excluded |  |  | restates R47 (pair checker: Both describe the valve being opened further while packing up… | We were packing up the alignment kit when the operator opened the discharge val… |
| R51 | situation | excluded |  |  | restates R46 (pair checker: Both records describe the operator opening the discharge valv… | The operator opened the discharge valve a bit more to top up the clear-well. |
| R52 | cue | excluded |  |  | restates R47 (pair checker: Both describe the vibration readout dropping within a minute … | I was still watching the vibration readout and saw it drop within a minute of t… |
| R27 | action | held | s1 |  | action | The technician looked at the flow meter after concluding alignment was fine. |
| R28 | observation | check | s1 | s1-pump-flow-reading | later observation, available from stage 1 | P-101 was only putting out about 110 m³/h. |
| R29 | cue | held | s1 |  | cue | The technician noticed that P-101 was putting out under a third of its 380 m³/h… |
| R17 | action | held | s1 |  | action | The team ran a throttle test at three different flow rates, recording vibration… |
| R18 | observation | check | s1 | s1-throttle-test | later observation, available from stage 1 | Above about 60% of design flow, vibration fell to 0.9 mm/s. |
| R53 | observation | excluded |  |  | restates R8 (pair checker: Both report the drive-end bearing velocity rising from 0.8 to … | The drive-end bearing velocity had gone from 0.8 to 2.4 millimetres per second … |
| R54 | observation | check | s1 | s1-vibration-alarm-timing | later observation, available from stage 1 | The vibration alarm came in at about two in the morning. |
| R30 | action | held | s1 |  | action | I had been working through the bearings as part of the mechanical checks. |
| R31 | cue | held | s1 |  | cue | The valve was the point where I stopped treating it as a mechanical fault. |
| R32 | turning_point | held | s1 |  | turning_point | I stopped treating the vibration as a mechanical fault and started looking at w… |
| R33 | hypothesis | held | s1 |  | hypothesis | I thought the vibration came from the pump running too far back on its curve, w… |
| R49 | action | excluded |  |  | restates R17 (pair checker: Both describe running the throttle test at three flow rates; … | We ran the pump at three flow rates in the throttle test. |
| R34 | alternative | held | s1 |  | alternative | I could have continued with more mechanical checks. |
| R66 | situation | excluded |  |  | near-duplicate of R50 | The team was packing up the alignment kit when the operator opened the discharg… |
| R67 | observation | excluded |  |  | restates R47 (pair checker: Both records describe the vibration readout dropping from abo… | The technician was still watching the vibration readout and saw it drop within … |
| R68 | evidence | excluded |  |  | restates R48 (pair checker: Both state that a misaligned coupling is unaffected by how fa… | A misaligned coupling doesn't care how far the valve is open. |
| R46 | action | held | s1 |  | action | An operator opened the discharge valve a bit more to top up the clear-well. |
| R47 | observation | check | s1 | s1-vibration-after-valve-opening | later observation, available from stage 1 | While we were packing up the alignment kit, I was still watching the vibration … |
| R48 | cue | held | s1 |  | cue | The drop with the valve opening stood out: a misaligned coupling doesn't care h… |
| R35 | decision | held | s1 |  | decision | I chose the throttle test to see whether the vibration followed the flow. |
| R36 | alternative | held | s1 |  | alternative | A smaller impeller was one option the technician considered a proper fix to sui… |
| R37 | alternative | held | s1 |  | alternative | A variable-speed drive was another option the technician considered a proper fi… |
| R38 | constraint | held | s1 |  | constraint | Either a smaller impeller or a variable-speed drive would have meant shutting t… |
| R39 | constraint | held | s1 |  | constraint | Either a smaller impeller or a variable-speed drive would have required a capit… |
| R40 | evidence | held | s1 |  | evidence | Raising the minimum-flow setpoint and recirculating to the intake well could be… |
| R19 | decision | held | s1 |  | decision | The technician asked operations to raise P-101's minimum-flow setpoint to 60% o… |
| R41 | problem_formulation | excluded |  |  | restates R35 (pair checker: Both say the throttle test was intended to determine whether … | The throttle test was meant to see whether the vibration followed the flow. |
| R55 | alternative | excluded |  |  | restates R36 (pair checker: Both identify a smaller impeller as a proper fix for the pump… | A smaller impeller would have been a proper fix so the pump suits the low flow. |
| R56 | alternative | excluded |  |  | restates R37 (pair checker: Both records identify a variable-speed drive as a proper fix … | A variable-speed drive would have been a proper fix so the pump suits the low f… |
| R57 | constraint | excluded |  |  | restates R38 (pair checker: Both records say that choosing either the smaller impeller or… | Both the smaller impeller and the variable-speed drive meant shutting the pump … |
| R58 | constraint | excluded |  |  | restates R39 (pair checker: Both records say that each option—the smaller impeller and th… | Both the smaller impeller and the variable-speed drive required a capital reque… |
| R59 | observation | excluded |  |  | restates R40 (pair checker: Both records say the same control-room actions could be done … | Raising the minimum-flow setpoint and recirculating to the intake well could be… |
| R20 | decision | held | s1 |  | decision | The excess flow was to be recirculated back to the intake well. |
| R21 | observation | held | s1 |  | observation after its stage's decision | Vibration stayed below 1.0 mm/s after the minimum-flow setpoint change. |
| R22 | outcome | closing |  |  | outcome | The vibration alarm cleared. |
| R23 | outcome | closing |  |  | outcome | P-101 had run normally since the setpoint change, as of the written account. |
| R42 | observation | held | s1 |  | observation after its stage's decision | The vibration alarm had gone off during the overnight low-demand period. |
| R44 | observation | held | s1 |  | observation after its stage's decision | Vibration stayed under 1.0 mm/s over the 24-hour period used to judge whether t… |
| R45 | action | held | s1 |  | action | The technician closed the job. |
| R60 | reflection | closing |  |  | reflection | The flow meter reading was there all along. |
| R61 | reflection | closing |  |  | reflection | I lost most of a morning on alignment. |
| R62 | reflection | closing |  |  | reflection | Next time I see vibration on a pump, I will check where it is running on its cu… |

## Drafts

### Brief

| Item | Record | Text |
| --- | --- | --- |
| b1 | R1 | The case account is from a senior mechanical technician at Riverside water treatment plant. |
| b2 | R2 | P-101 is one of two raw-water pumps that feed the plant from the intake well. |
| b3 | R3 | P-101 is a 75 kW end-suction centrifugal pump. |
| b4 | R4 | P-101 has a flexible coupling. |
| b5 | R5 | P-101 is rated at 380 m³/h. |
| b6 | R6 | The coupling was replaced on 15 February. |
| b7 | R7 | The vibration alarm limit is 2.0 mm/s. |
| b8 | R8 | Drive-end bearing vibration velocity rose: 0.8 mm/s → 2.4 mm/s over about 3 h. |
| b9 | R9 | The condition-monitoring system raised a vibration alarm on P-101 at about 02:00. |

### Stage s1 (turning point R32)

Released at the start:

- s1-1 (R24): One filter bed was out for media replacement.
- s1-2 (R25): Plant demand was low.
- s1-3 (R26): P-101 had been throttled back for days.

| Check | Records | Name | Aliases | Result | Trigger |
| --- | --- | --- | --- | --- | --- |
| s1-laser-alignment-check | R14, R15 | Laser alignment check | Coupling alignment; Shaft alignment readings; What were the offset and angularity? | Laser alignment: The offset was 0.02 mm, and the angularity was within tolerance. |  |
| s1-pump-flow-reading | R28 | Pump flow reading | Flow meter reading; Pump output; How much water was P-101 delivering? | P-101 flow meter: The flow rate was about 110 m³/h. |  |
| s1-throttle-test | R18 | Throttle test | Vibration at different flows; Variable-flow vibration test; What vibration readings did the throttle test give? | Vibration during the throttle test: The reading fell to 0.9 mm/s above about 60% of design flow. |  |
| s1-vibration-alarm-timing | R54 | Vibration alarm timing | Alarm time; Alarm timestamp; When did the alarm come in? | Vibration alarm timing: The alarm came in at about two in the morning. |  |
| s1-vibration-after-valve-opening | R47 | Vibration after valve opening | Discharge valve and vibration; Vibration during the valve adjustment; What did the vibration readout show when the valve was opened further? | Vibration after the discharge valve was opened a bit more: The readout dropped from about 2.4 mm/s to 1.6 mm/s within a minute while the alignment kit was being packed up. | yes |

- Frame before: I was treating the vibration as a mechanical fault and checking alignment and bearings, initially about 70% sure it was shaft misalignment.
- Trigger record: R31
- Frame after: I saw it as the pump running too far back on its curve, with recirculation inside the impeller. (names a new explanation: yes)
- Behavior change: Instead of doing more mechanical checks, I set up the throttle test to see whether the vibration followed the flow.
- Acceptable alternative frames: Flow-dependent hydraulic vibration, with the exact mechanism still unknown; Unsteady hydraulic forces from operating far below the pump’s design capacity; A mechanical issue may contribute, but it doesn’t explain the vibration on its own
- Survival question: After seeing the Vibration after valve opening check, does your explanation still hold? Why or why not?
- Hint 1: Which single check would best confirm or rule out your explanation?
- Hint 2: What would you expect that check to show if you’re right, and what would it mean if it showed nothing wrong?
- Hint 3: Look at the Vibration after valve opening check.
- Trigger reason (LLM): R31 identifies the valve adjustment as the turning point, and this check captures the immediate drop in vibration that prompted the shift before the throttle test.
- Held back (30): R43, R10, R11, R12, R63, R64, R13, R16, R27, R29, R17, R30, R31, R32, R33, R34, R46, R48, R35, R36, R37, R38, R39, R40, R19, R20, R21, R42, R44, R45

### Closing

- Outcomes: R22, R23
- Open questions: none
- Reflections: R65, R60, R61, R62
- Excluded (14): R50, R51, R52, R53, R49, R66, R67, R68, R41, R55, R56, R57, R58, R59
