# Compile report: pump_p101

Case `pump-p101`: 59 records, 1 stage(s). Lesson file: `data/lessons/pump_p101.json`. Version 1, reviewed: false. LLM calls: 3 (llm_calls IDs 14-16).

## For the reviewer

- R58 held back from check C2: no neutral content. "It didn't sound like a misaligned pump."
- Stage s1: turning point R40's trigger is unknown, so the LLM proposed it (Q30): trigger R16 (evidence) "The offset and angularity results showed the technician that alignment was fine.", trigger check s1-laser-alignment-check. Reason: R16 records the technician's conclusion from the offset and angularity readings, and R40 ties the loss of confidence directly to alignment coming back fine.
- Check s1-discharge-valve-vibration-check (R24) comes after turning point R40 in the case, but the novice can ask for it before stage s1's turning point. Hold it back if it gives the turning point away.
- Check s1-throttle-test (R18) comes after turning point R40 in the case, but the novice can ask for it before stage s1's turning point. Hold it back if it gives the turning point away.
- Stage s1: the frame after names no new explanation (Q27 c): "Not shaft misalignment; the cause was unknown.". The classifier counts a clear drop of the frame before as reaching it (Q27 b).
- R41 excluded, but the pair checker's note says it adds something: restates R23 (pair checker: Both records describe the operator opening the discharge valve a bit more; the new record adds that this happened while the alignment kit was being packed up.) (Q20: move the detail into the released text of the record it restates, if it matters)
- R50 excluded, but the pair checker's note says it adds something: restates R9 (pair checker: Both records report the P-101 vibration alarm at about 02:00; the new record adds the date, 1 March.) (Q20: move the detail into the released text of the record it restates, if it matters)
- R52 excluded, but the pair checker's note says it adds something: restates R13 (pair checker: Both records refer to the alignment check; the new record adds that it was at 09:00.) (Q20: move the detail into the released text of the record it restates, if it matters)
- R53 excluded, but the pair checker's note says it adds something: restates R23 (pair checker: Both records describe the discharge valve being opened; the new record adds that it happened around 11:00, before the throttle test.) (Q20: move the detail into the released text of the record it restates, if it matters)
- R54 excluded, but the pair checker's note says it adds something: restates R17 (pair checker: Both records describe the same throttle test; the new record adds when it ran.) (Q20: move the detail into the released text of the record it restates, if it matters)
- R55 excluded, but the pair checker's note says it adds something: restates R19 (pair checker: Both refer to the change to P-101’s minimum-flow setpoint; the new record adds that it occurred at 15:00.) (Q20: move the detail into the released text of the record it restates, if it matters)
- R30 excluded, but the pair checker's note says it adds something: restates R19 (pair checker: Both concern raising the minimum-flow setpoint and recirculating excess flow to the intake well; the new record adds that it could be done that afternoon from the control room.) (Q20: move the detail into the released text of the record it restates, if it matters)
- R31 excluded, but the pair checker's note says it adds something: restates R9 (pair checker: Both describe the P-101 vibration alarm during the overnight period; the new record adds that demand was low.) (Q20: move the detail into the released text of the record it restates, if it matters)
- R33 excluded, but the pair checker's note says it adds something: restates R20 (pair checker: Both report vibration below 1.0 mm/s after the minimum-flow change; the new record adds that it remained so for 24 hours, including the overnight low-demand period.) (Q20: move the detail into the released text of the record it restates, if it matters)
- Assignment: stage 1: turning point R40 has no known trigger; the LLM proposes it (Q30)

## Structural checks

- All pass.

## Similar to held-back records (Q21 b, leak_threshold 0.70)

Each sentence below is shown before its stage's reveal and is at least this similar to a held-back record of that stage or a later one (an action that names a check is not counted). Reword it, or accept it.

| Where | Sentence | Held-back record | Score |
| --- | --- | --- | ---: |
| brief b6 | The coupling was replaced on 15 February. | R10: The technician noted that the coupling had just been replaced. | 0.71 |
| check s1-throttle-test result | Vibration during the throttle test: 0.9 mm/s above about 60 % of design flow. | R20: Vibration stayed below 1.0 mm/s after the minimum-flow change. | 0.71 |

## Key terms

- Kept (17): low-flow operation, cavitation, cavitate, cavitating, vapor bubble, bubble collapse, recirculation, recirculate, recirculated, minimum-flow setpoint, minimum-flow bypass, smaller impeller, impeller trim, variable-speed drive, VSD, variable-frequency drive, VFD

## Assignment

| Record | Type | Placement | Stage | Lesson | Why | Content |
| --- | --- | --- | --- | --- | --- | --- |
| R1 | situation | brief |  | b1 | early situation | The account is from a senior mechanical technician at Riverside water treatment… |
| R2 | system_context | brief |  | b2 | early system_context | P-101 is one of two raw-water pumps that feed the plant from the intake well. |
| R3 | system_context | brief |  | b3 | early system_context | P-101 is a 75 kW end-suction centrifugal pump. |
| R4 | system_context | brief |  | b4 | early system_context | P-101 is on a flexible coupling. |
| R5 | system_context | brief |  | b5 | early system_context | P-101 is rated at 380 m³/h. |
| R6 | system_context | brief |  | b6 | early system_context | The coupling was replaced on 15 February. |
| R7 | system_context | brief |  | b7 | early system_context | The vibration alarm limit is 2.0 mm/s. |
| R37 | constraint | brief |  | b8 | early constraint | P-101 couldn't be taken out of service, so anything that needed a shutdown was … |
| R32 | resolution_criterion | held | s1 |  | resolution_criterion | I wanted vibration below 1.5 mm/s for a full 24 hours, including the overnight … |
| R8 | observation | brief |  | b9 | early observation | Velocity at the drive-end bearing rose from 0.8 mm/s to 2.4 mm/s over about thr… |
| R9 | observation | brief |  | b10 | early observation | The condition-monitoring system raised a vibration alarm on P-101 at about 02:0… |
| R10 | cue | held | s1 |  | cue | The technician noted that the coupling had just been replaced. |
| R11 | hypothesis | held | s1 |  | hypothesis | The technician suspected shaft misalignment because the coupling had just been … |
| R12 | action | held | s1 |  | action | The technician asked for a laser alignment check when they came in at 07:00. |
| R56 | action | held | s1 |  | action | I stood next to the pump for a few minutes. |
| R57 | observation | check | s1 | s1-pump-sound-check | later observation, available from stage 1 | There was a crackling noise from the suction side, like gravel going through th… |
| R58 | observation | held | s1 |  | no neutral content (interpretation only), per the compiler's texts draft | It didn't sound like a misaligned pump. |
| R59 | evidence | held | s1 |  | evidence | Even after noting the noise, I still thought the coupling was the most likely p… |
| R13 | action | held | s1 |  | action | The team performed the laser alignment check. |
| R14 | observation | check | s1 | s1-laser-alignment-check | later observation, available from stage 1 | The offset was 0.02 mm. |
| R15 | observation | check | s1 | s1-laser-alignment-check | later observation, available from stage 1 | The angularity was within tolerance. |
| R16 | evidence | held | s1 |  | evidence | The offset and angularity results showed the technician that alignment was fine. |
| R38 | evidence | excluded |  |  | restates R11 (pair checker: Both records state that the recently replaced coupling led th… | The coupling had been replaced only two weeks before, which was why the technic… |
| R39 | hypothesis | held | s1 |  | hypothesis | Before the alignment check, the technician was fairly sure alignment was causin… |
| R40 | turning_point | held | s1 |  | turning_point | After the alignment came back fine, the technician “wasn't sure of anything for… |
| R41 | situation | excluded |  |  | restates R23 (pair checker: Both records describe the operator opening the discharge valv… | We were packing up the alignment kit when the operator opened the discharge val… |
| R42 | observation | excluded |  |  | restates R24 (pair checker: Both records describe the vibration reading dropping from abo… | I was still watching the vibration readout when it dropped from about 2.4 to 1.… |
| R43 | evidence | excluded |  |  | restates R25 (pair checker: Both records state that a misaligned coupling would not depen… | A misaligned coupling doesn't care how far the valve is open. |
| R23 | action | held | s1 |  | action | An operator opened the discharge valve a bit more to top up the clear-well. |
| R24 | observation | check | s1 | s1-discharge-valve-vibration-check | later observation, available from stage 1 | The expert was still watching the vibration readout and saw it drop after the o… |
| R25 | evidence | held | s1 |  | evidence | The expert took the vibration drop after the valve opening as evidence against … |
| R50 | observation | excluded |  |  | restates R9 (pair checker: Both records report the P-101 vibration alarm at about 02:00; … | The P-101 vibration alarm occurred at about 02:00 on 1 March. |
| R51 | situation | excluded |  |  | restates R12 (pair checker: Both records say the expert/technician came in at 07:00; the … | The expert came in at 07:00. |
| R52 | action | excluded |  |  | restates R13 (pair checker: Both records refer to the alignment check; the new record add… | The alignment check was at 09:00. |
| R53 | action | excluded |  |  | restates R23 (pair checker: Both records describe the discharge valve being opened; the n… | The discharge-valve opening was around 11:00, before the throttle test. |
| R54 | action | excluded |  |  | restates R17 (pair checker: Both records describe the same throttle test; the new record … | The throttle test ran from about 12:30 to 14:00. |
| R55 | action | excluded |  |  | restates R19 (pair checker: Both refer to the change to P-101’s minimum-flow setpoint; th… | The minimum-flow setpoint change was at 15:00. |
| R47 | situation | excluded |  |  | near-duplicate of R41 | The team was packing up the alignment kit when the operator opened the discharg… |
| R48 | action | excluded |  |  | near-duplicate of R23 | An operator opened the discharge valve a bit more to top up the clear-well. |
| R49 | observation | excluded |  |  | restates R24 (pair checker: Both records describe the vibration dropping from about 2.4 t… | The expert was still watching the vibration readout and saw it drop within a mi… |
| R17 | action | held | s1 |  | action | The team ran a throttle test at three different flow rates, recording vibration… |
| R18 | observation | check | s1 | s1-throttle-test | later observation, available from stage 1 | Above about 60 % of design flow, vibration fell to 0.9 mm/s. |
| R26 | alternative | held | s1 |  | alternative | A smaller impeller would have been a proper fix to make P-101 suit the low flow. |
| R27 | alternative | held | s1 |  | alternative | A variable-speed drive would have been a proper fix to make P-101 suit the low … |
| R28 | constraint | held | s1 |  | constraint | Both the smaller impeller and the variable-speed drive meant shutting the pump … |
| R29 | constraint | held | s1 |  | constraint | Both the smaller impeller and the variable-speed drive meant a capital request. |
| R30 | observation | excluded |  |  | restates R19 (pair checker: Both concern raising the minimum-flow setpoint and recirculat… | Raising the minimum-flow setpoint and recirculating to the intake well could be… |
| R19 | decision | held | s1 |  | decision | The technician asked operations to raise P-101's minimum-flow setpoint to 60 % … |
| R20 | observation | held | s1 |  | observation after its stage's decision | Vibration stayed below 1.0 mm/s after the minimum-flow change. |
| R21 | outcome | closing |  |  | outcome | The vibration alarm cleared. |
| R22 | outcome | closing |  |  | outcome | The pump has run normally since. |
| R31 | observation | excluded |  |  | restates R9 (pair checker: Both describe the P-101 vibration alarm during the overnight p… | The vibration alarm had occurred during the overnight low-demand period. |
| R33 | observation | excluded |  |  | restates R20 (pair checker: Both report vibration below 1.0 mm/s after the minimum-flow c… | Vibration stayed under 1.0 mm/s through the 24-hour check, including the overni… |
| R34 | action | held | s1 |  | action | I closed the job the next afternoon. |
| R35 | situation | start | s1 | s1-1 | later situation | The standby pump, P-102, was in the workshop for a mechanical seal repair. |
| R36 | system_context | start | s1 | s1-2 | later system_context | P-101 was the only raw-water pump available. |
| R44 | observation | held | s1 |  | observation after its stage's decision | The flow meter reading was there all along. |
| R45 | reflection | closing |  |  | reflection | I lost most of a morning on alignment. |
| R46 | reflection | closing |  |  | reflection | Next time I see vibration on a pump, I will check where it is running on its cu… |

## Drafts

### Brief

| Item | Record | Text |
| --- | --- | --- |
| b1 | R1 | The account is from a senior mechanical technician at Riverside water treatment plant. |
| b2 | R2 | P-101 is one of two raw-water pumps that feed the plant from the intake well. |
| b3 | R3 | P-101 is a 75 kW end-suction centrifugal pump. |
| b4 | R4 | P-101 is on a flexible coupling. |
| b5 | R5 | P-101 is rated at 380 m³/h. |
| b6 | R6 | The coupling was replaced on 15 February. |
| b7 | R7 | The vibration alarm limit is 2.0 mm/s. |
| b8 | R37 | P-101 could not be taken out of service. Checks requiring a shutdown were not available. |
| b9 | R8 | Drive-end bearing vibration velocity: 0.8 mm/s -> 2.4 mm/s over about three hours. |
| b10 | R9 | The condition-monitoring system raised a vibration alarm on P-101 at about 02:00. |

### Stage s1 (turning point R40)

Released at the start:

- s1-1 (R35): The standby pump, P-102, was in the workshop for a mechanical seal repair.
- s1-2 (R36): P-101 was the only raw-water pump available.

| Check | Records | Name | Aliases | Result | Trigger |
| --- | --- | --- | --- | --- | --- |
| s1-pump-sound-check | R57 | Pump sound check | What does the pump sound like?; Listen beside the pump; Check the operating noise | Pump sound: A crackling noise came from the suction side, like gravel going through the casing. |  |
| s1-laser-alignment-check | R14, R15 | Laser alignment check | Check the coupling alignment; What are the offset and angularity?; Show the laser alignment readings | Laser alignment: The offset was 0.02 mm. The angularity was within tolerance. | yes |
| s1-discharge-valve-vibration-check | R24 | Discharge valve vibration check | What did the vibration readout show when the valve opened further?; Vibration before and after opening the discharge valve; Check vibration during the valve adjustment | Vibration after the discharge valve was opened further: about 2.4 mm/s -> 1.6 mm/s within a minute. |  |
| s1-throttle-test | R18 | Throttle test | Check vibration at different flow rates; What were the vibration readings during the flow test?; Compare vibration across flow settings | Vibration during the throttle test: 0.9 mm/s above about 60 % of design flow. |  |

- Frame before: The technician was fairly sure shaft misalignment was causing the vibration—“maybe 70 percent.”
- Trigger record: R16
- Frame after: Not shaft misalignment; the cause was unknown. (names a new explanation: no)
- Behavior change: After an operator opened the discharge valve and the vibration dropped, the team shifted to testing how vibration changed with flow, recording it at three different flow rates.
- Acceptable alternative frames: Vibration from operating the pump at too low a flow; Possible cavitation, suggested by the gravel-like suction-side noise
- Survival question: After seeing the Laser alignment check, does your explanation still hold? What about the check makes you keep or revise it?
- Hint 1: Which single check would best confirm or rule out your explanation?
- Hint 2: What would you expect that check to show if you're right, and what would it mean if it showed nothing wrong?
- Hint 3: Try the Laser alignment check.
- Trigger reason (LLM): R16 records the technician's conclusion from the offset and angularity readings, and R40 ties the loss of confidence directly to alignment coming back fine.
- Held back (22): R32, R10, R11, R12, R56, R58, R59, R13, R16, R39, R40, R23, R25, R17, R26, R27, R28, R29, R19, R20, R34, R44

### Closing

- Outcomes: R21, R22
- Open questions: none
- Reflections: R45, R46
- Excluded (16): R38, R41, R42, R43, R50, R51, R52, R53, R54, R55, R47, R48, R49, R30, R31, R33
