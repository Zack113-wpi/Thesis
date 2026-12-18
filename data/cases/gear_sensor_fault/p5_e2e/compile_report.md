# Compile report: gear_412_e2e

Case `gear-412`: 76 records, 1 stage(s). Lesson file: `data/cases/gear_sensor_fault/p5_e2e/gear_412_e2e.json`. Version 1, reviewed: false. LLM calls: 3 (llm_calls IDs 1-3).

## For the reviewer

- Stage s1: no check is linked to the trigger cue R24; the LLM chose s1-post-swap-maintenance-message (The post-swap readout still reported the fault on the right, showing that it had not followed the sensor to the left.). The structural checks accept it (Q48); check that it is what changed the expert's mind.
- Stage s1: the frame after names no new explanation (Q27 c): "Not the swapped sensor: the fault stayed on the right side, and the cause was unknown.". The classifier counts a clear drop of the frame before as reaching it (Q27 b).
- Assignment: stage 1: no check of the stage is the trigger cue R24 or linked to it

## Structural checks

- All pass.

## Similar to held-back records (Q21 b, leak_threshold 0.70)

Each sentence below is shown before its stage's reveal and is at least this similar to a held-back record of that stage or a later one (an action that names a check is not counted). Reword it, or accept it.

| Where | Sentence | Held-back record | Score |
| --- | --- | --- | ---: |
| check s1-post-swap-maintenance-message result | Post-swap maintenance message: After the left and right downlock sensors were swapped, the readout was “R MLG downlock sensor: open circuit”. | R20: I gap-checked both downlock sensors after the swap. | 0.70 |

## Key terms

- Kept (16): harness chafing, chafed, chafe, split cushion, insulation wear, insulation worn through, intermittent open circuit, wire replacement, replace damaged wires, clamp replacement, replace the clamp, cushioned clamp, cushion replacement, harness replacement, replace the harness, new harness

## Assignment

| Record | Type | Placement | Stage | Lesson | Why | Content |
| --- | --- | --- | --- | --- | --- | --- |
| R1 | situation | brief |  | b1 | early situation | The author was a licensed aircraft maintenance engineer (B1) at a regional airl… |
| R2 | system_context | brief |  | b2 | early system_context | Aircraft 412 was one of the station's twin-engine regional jets. |
| R3 | system_context | brief |  | b3 | early system_context | Inductive proximity sensors sense the landing gear positions. |
| R4 | system_context | brief |  | b4 | early system_context | The proximity switch electronics unit (PSEU) reads the landing gear proximity s… |
| R5 | system_context | brief |  | b5 | early system_context | The downlock sensor on each main gear sits on the side brace. |
| R6 | system_context | brief |  | b6 | early system_context | The downlock sensor tells the PSEU when the lock link is over centre. |
| R58 | constraint | brief |  | b7 | early constraint | There was no spare aircraft at the station. |
| R59 | constraint | brief |  | b8 | early constraint | Aircraft 412 flew the 06:10 first departure every morning. |
| R60 | constraint | brief |  | b9 | early constraint | All pre-release checks had to fit between the last arrival at about 22:30 and r… |
| R40 | resolution_criterion | held | s1 |  | resolution_criterion | Three clean gear swings with the PSEU page showing no dropout. |
| R41 | resolution_criterion | held | s1 |  | resolution_criterion | A wiggle test on the harness along the side brace with the gear down. |
| R42 | resolution_criterion | held | s1 |  | resolution_criterion | Ten flight cycles with no gear messages to close the job. |
| R7 | evidence | held | s1 |  | evidence | The fleet had replaced several of these sensors this year. |
| R8 | observation | check | s1 | s1-initial-caution-timing | later observation, available from stage 1 | The crew got a GEAR FAULT caution after takeoff on the 06:10 first departure. |
| R9 | observation | check | s1 | s1-caution-behavior | later observation, available from stage 1 | The GEAR FAULT caution cleared by itself. |
| R10 | observation | check | s1 | s1-gear-retraction | later observation, available from stage 1 | The gear retracted normally. |
| R11 | observation | check | s1 | s1-gear-extension | later observation, available from stage 1 | The gear later extended normally. |
| R12 | observation | check | s1 | s1-initial-maintenance-message | later observation, available from stage 1 | The maintenance message was "R MLG downlock sensor: open circuit". |
| R13 | hypothesis | held | s1 |  | hypothesis | I suspected the right downlock sensor. |
| R55 | evidence | held | s1 |  | evidence | The fleet had replaced several of that sensor this year. That replacement histo… |
| R56 | hypothesis | held | s1 |  | hypothesis | I was fairly sure it was the right downlock sensor, maybe 80 percent. |
| R57 | reflection | closing |  |  | reflection | After the swap came back with the fault still on the right, I wasn't sure of an… |
| R14 | action | held | s1 |  | action | I measured the right downlock sensor's resistance. |
| R15 | observation | check | s1 | s1-right-downlock-sensor-resistance | later observation, available from stage 1 | The right downlock sensor's resistance was within limits. |
| R16 | action | held | s1 |  | action | I checked the right downlock sensor's target gap. |
| R17 | observation | check | s1 | s1-right-downlock-target-gap | later observation, available from stage 1 | The right downlock sensor's target gap was within limits. |
| R45 | evidence | excluded |  |  | restates R7 (pair checker: Both say the fleet replaced several of the sensors this year; … | The fleet had replaced several of that downlock sensor part this year. |
| R46 | hypothesis | held | s1 |  | hypothesis | Before the swap, the expert was fairly sure it was the sensor, estimating their… |
| R47 | reflection | closing |  |  | reflection | After the swap came back with the fault still on the right, the expert said, “I… |
| R18 | action | held | s1 |  | action | I swapped the left and right downlock sensors. |
| R19 | action | held | s1 |  | action | I rigged both downlock sensors after the swap. |
| R20 | action | held | s1 |  | action | I gap-checked both downlock sensors after the swap. |
| R48 | resolution_criterion | excluded |  |  | restates R41 (pair checker: Both specify the wiggle test on the harness along the side br… | Before release, I wanted the wiggle test on the harness along the side brace wi… |
| R49 | observation | excluded |  |  | restates R43 (pair checker: Both state that by 14 November the team had ten flight cycles… | We had the ten flight cycles with no gear messages by 14 November. |
| R50 | action | excluded |  |  | restates R44 (pair checker: Both records say the expert closed the job on 14 November.) | I closed the job on 14 November. |
| R21 | action | held | s1 |  | action | I released the aircraft after the sensor swap, rigging and gap checks. |
| R22 | observation | check | s1 | s1-later-departure-cautions | later observation, available from stage 1 | The 06:10 departure got the same GEAR FAULT caution. |
| R23 | observation | check | s1 | s1-post-swap-maintenance-message | later observation, available from stage 1 | The same maintenance message came back, still for the right main gear. |
| R24 | cue | held | s1 |  | cue | The fault had stayed on the right side; it had not followed the sensor. |
| R25 | turning_point | held | s1 |  | turning_point | The sensor swap shifted the focus from the suspect sensor to the fault that sta… |
| R62 | observation | excluded |  |  | near-duplicate of R36 | Every open-circuit entry on that PSEU channel was logged in the first fifteen s… |
| R63 | observation | excluded |  |  | near-duplicate of R37 | There were no open-circuit entries on that channel with the gear down and locke… |
| R64 | observation | excluded |  |  | near-duplicate of R38 | There were no open-circuit entries on that channel in cruise with the gear up. |
| R65 | observation | excluded |  |  | near-duplicate of R62 | On that PSEU channel, every open-circuit entry was logged in the first fifteen … |
| R66 | observation | excluded |  |  | near-duplicate of R63 | There were no open-circuit entries on that channel with the gear down and locke… |
| R67 | observation | excluded |  |  | near-duplicate of R64 | There were no open-circuit entries on that channel in cruise with the gear up. |
| R51 | decision | held | s1 |  | decision | I noted that the PSEU open-circuit entries were all logged while the gear was i… |
| R26 | action | held | s1 |  | action | We put the aircraft on jacks. |
| R53 | observation | excluded |  |  | restates R8 (pair checker: Both describe the same roughly 20-second GEAR FAULT caution af… | The crew had a GEAR FAULT caution for about twenty seconds after takeoff on the… |
| R54 | observation | excluded |  |  | restates R23 (pair checker: Both records report the right main gear downlock sensor open-… | The maintenance message was right main gear downlock sensor, open circuit. |
| R35 | action | held | s1 |  | action | I pulled the PSEU fault history. |
| R36 | observation | held | s1 |  | observation after its stage's decision | Every open-circuit entry on that channel was logged in the first fifteen second… |
| R37 | observation | held | s1 |  | observation after its stage's decision | There were no open-circuit entries on that channel with the gear down and locke… |
| R38 | observation | held | s1 |  | observation after its stage's decision | There were no open-circuit entries on that channel in cruise with the gear up. |
| R39 | hypothesis | held | s1 |  | hypothesis | I still put it down to the sensor because a failing sensor can go open intermit… |
| R74 | evidence | excluded |  |  | near-duplicate of R7 | The fleet had replaced several of that sensor part this year. |
| R75 | hypothesis | held | s1 |  | hypothesis | I was fairly sure it was the sensor, maybe 80 percent. |
| R76 | reflection | closing |  |  | reflection | After the swap came back with the fault still on the right, I wasn't sure of an… |
| R52 | action | excluded |  |  | near-duplicate of R35 | I pulled the PSEU fault history. |
| R27 | action | held | s1 |  | action | We did gear swings. |
| R28 | observation | held | s1 |  | observation after its stage's decision | We found the downlock sensor harness chafed at a clamp on the right side brace. |
| R29 | observation | held | s1 |  | observation after its stage's decision | The clamp's cushion had split. |
| R30 | observation | held | s1 |  | observation after its stage's decision | The insulation on two wires was worn through. |
| R31 | action | held | s1 |  | action | We replaced the two wires from the gear-leg disconnect bracket to the sensor co… |
| R32 | action | held | s1 |  | action | We fitted a new clamp with its cushion. |
| R33 | outcome | closing |  |  | outcome | The aircraft was released after the wires and clamp were replaced. |
| R34 | outcome | closing |  |  | outcome | The aircraft had no gear messages after the 11 November release through the dat… |
| R43 | observation | held | s1 |  | observation after its stage's decision | The team had ten flight cycles with no gear messages. |
| R44 | action | held | s1 |  | action | The expert closed the job. |
| R68 | alternative | held | s1 |  | alternative | The cleanest fix would have been a complete new harness for the right downlock … |
| R69 | constraint | held | s1 |  | constraint | The supplier had a five-day lead time for a complete new harness. |
| R70 | constraint | held | s1 |  | constraint | The aircraft would have sat on the ground for the entire five-day wait for a ne… |
| R71 | constraint | held | s1 |  | constraint | The wiring manual allows replacing individual damaged wires. |
| R72 | evidence | held | s1 |  | evidence | The team could replace the two wires and the clamp that night. |
| R73 | decision | held | s1 |  | decision | The expert chose to replace the two damaged wires and the clamp rather than wai… |
| R61 | decision | held | s1 |  | decision | The expert ruled out anything that would keep the aircraft on the ground longer… |

## Drafts

### Brief

| Item | Record | Text |
| --- | --- | --- |
| b1 | R1 | A licensed aircraft maintenance engineer (B1) worked at a regional airline line station. |
| b2 | R2 | Aircraft 412 was one of the station's twin-engine regional jets. |
| b3 | R3 | Inductive proximity sensors detect the landing gear positions. |
| b4 | R4 | The proximity switch electronics unit (PSEU) reads the landing gear proximity sensors. |
| b5 | R5 | Each main gear downlock sensor is mounted on the side brace. |
| b6 | R6 | The downlock sensor signals the PSEU when the lock link is over centre. |
| b7 | R58 | There was no spare aircraft at the station. |
| b8 | R59 | Aircraft 412 flew the 06:10 first departure every morning. |
| b9 | R60 | All pre-release checks had to fit between the last arrival at about 22:30 and release by 05:40. |

### Stage s1 (turning point R25)

| Check | Records | Name | Aliases | Result | Trigger |
| --- | --- | --- | --- | --- | --- |
| s1-initial-caution-timing | R8 | Initial caution timing | When did the crew first get the caution?; Timing of the first caution; When did the caution appear relative to takeoff? | Initial caution timing: The crew received a GEAR FAULT caution about 20 seconds after takeoff on the 06:10 first departure. |  |
| s1-caution-behavior | R9 | Caution behavior | What happened to the caution?; Did the caution stay on?; How did the caution behave after it appeared? | Caution behavior: The GEAR FAULT caution cleared by itself. |  |
| s1-gear-retraction | R10 | Gear retraction | Did the gear retract?; Gear-up operation; What happened when the gear was raised? | Gear retraction: The gear retracted. |  |
| s1-gear-extension | R11 | Gear extension | Did the gear extend?; Gear-down operation; What happened when the gear was lowered? | Gear extension: The gear later extended. |  |
| s1-initial-maintenance-message | R12 | Initial maintenance message | What maintenance message was recorded first?; Original maintenance readout; First maintenance diagnostic message | Initial maintenance message: The readout was “R MLG downlock sensor: open circuit”. |  |
| s1-right-downlock-sensor-resistance | R15 | Right downlock sensor resistance | Resistance of the right downlock sensor; Right downlock sensor ohm reading; What was the right downlock sensor's resistance? | Right downlock sensor resistance: The reading was within limits. |  |
| s1-right-downlock-target-gap | R17 | Right downlock target gap | Right sensor-to-target clearance; Gap at the right downlock sensor; How far was the right downlock sensor from its target? | Right downlock target gap: The gap was within limits. |  |
| s1-later-departure-cautions | R22 | Later departure cautions | What cautions appeared on the later 06:10 departure?; Caution indications on the later flight; What did the crew see on the subsequent departure? | Later departure cautions: The crew received a GEAR FAULT caution on the 06:10 departure. |  |
| s1-post-swap-maintenance-message | R23 | Post-swap maintenance message | Maintenance readout after the sensor swap; What message was recorded after the sensors were switched?; Diagnostic message after exchanging the downlock sensors | Post-swap maintenance message: After the left and right downlock sensors were swapped, the readout was “R MLG downlock sensor: open circuit”. | yes |

- Frame before: I was fairly sure—maybe 80 percent—that the right downlock sensor was at fault.
- Trigger record: R24
- Frame after: Not the swapped sensor: the fault stayed on the right side, and the cause was unknown. (names a new explanation: no)
- Behavior change: We put the aircraft on jacks and did gear swings.
- Acceptable alternative frames: Intermittent fault in the right-side sensor wiring; Poor connection at a right-side connector; Fault in the PSEU input for the right downlock sensor
- Survival question: After seeing the Post-swap maintenance message, does your explanation still hold? What about that check makes you keep or revise it?
- Hint 1: Which single check would best confirm or rule out your explanation?
- Hint 2: What would you expect that check to show if you were right, and what would it mean for your explanation if it showed nothing wrong?
- Hint 3: Look at the Post-swap maintenance message.
- Trigger reason (LLM): The post-swap readout still reported the fault on the right, showing that it had not followed the sensor to the left.
- Held back (39): R40, R41, R42, R7, R13, R55, R56, R14, R16, R46, R18, R19, R20, R21, R24, R25, R51, R26, R35, R36, R37, R38, R39, R75, R27, R28, R29, R30, R31, R32, R43, R44, R68, R69, R70, R71, R72, R73, R61

### Closing

- Outcomes: R33, R34
- Open questions: none
- Reflections: R57, R47, R76
- Excluded (14): R45, R48, R49, R50, R62, R63, R64, R65, R66, R67, R53, R54, R74, R52
