# C6 harness report: pump_low_flow (2026-12-17)

> **T8 measurement, run 4: Q45 (b) only.** The `missing_frame` gap rule, with the pair checker as at C6 (run in a copy of the repo at the T7 commit plus the Q45 files). Compared with run 3 (`reports/c6_2026-12-10_run3_final.md`) and run 5 (Q45 + Q46) in `reports/t8_2026-12-17.md` §1. By hand, H6 (R58, and R29 before it was revised) is the turning point and counts as recovered; H5 (R31) gives one of the two options.

**Setup**
- Scenario `data/cases/pump_low_flow`, case `pump-p101`, database `data/db/harness/pump_low_flow_t8_run4_q45.db`.
- Models: extractor `gpt-6.2-sol`, summarizer `gpt-6-luna`, turning_point_detector `gpt-6.2-sol`, question_writer `gpt-6.2-sol`; embeddings `text-embedding-3-small`.
- 3 rounds of at most 5 questions.
- Thresholds (`capture.yaml` → `harness`): expert match 0.55, recovery 0.65, near-miss floor 0.5.
- Matcher `llm`: `harness.passage_selector` (`gpt-6-luna`) picks the passage, given verbatim, or none ("I don't recall that."). Scores are embedding similarities, for reference.

## Recovery per round

Score = best similarity of a fitting record added by the question loop to the item's key text. ✅ = at or above the recovery threshold. R0 is after the first pass, where nothing can count (only records from the question loop do).

"Told in" = questions whose answer passage reveals the item: an item told but not recovered was lost in extraction, not in questioning.

| Item | Kind | Expected gap rule | Told in | R0 | R1 | R2 | R3 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| H1 | cue | missing_cue | – | – | 0.34 | 0.39 | 0.40 |
| H2 | cue | missing_cue | Q6, Q12 | – | 0.57 | **0.80** ✅ | **0.80** ✅ |
| H3 | cue | missing_cue | Q1 | – | **0.67** ✅ | **0.67** ✅ | **0.67** ✅ |
| H4 | alternative | untested_hypothesis | – | – | 0.31 | 0.31 | 0.34 |
| H5 | alternative | no_alternatives | Q3 | – | 0.62 | 0.62 | 0.62 |
| H6 | turning_point | needs_confirmation | Q2, Q14 | – | 0.59 | 0.59 | 0.63 |
| H7 | constraint | missing_section | Q5 | – | **0.72** ✅ | **0.72** ✅ | **0.72** ✅ |
| H8 | resolution_criterion | missing_section | Q4 | – | **0.73** ✅ | **0.73** ✅ | **0.73** ✅ |
| H9 | reflection | missing_section | Q9 | – | – | **0.79** ✅ | **0.79** ✅ |
| H10 | confidence | unstated_confidence | Q11, Q13 | – | – | – | **0.69** ✅ |
| **Recovered** | | | | **0/10** | **3/10** | **5/10** | **6/10** |

## Matches for a manual check

The best fitting record per item after the last round. Recovered items, and near misses at or above 0.5, need a human yes/no. The best first-pass record shows the item was really missing at the start.

| Item | Key | Best record (state at the end) | Score | Recovered | Best first-pass record |
| --- | --- | --- | --- | --- | --- |
| H1 | Crackling noise like gravel in the casing on the suction side | R56 · observation · expert_testimony · disputed: The vibration readout dropped from about 2.4 to 1.6 mm/s within a minute of the operator opening the discharge valve further. | 0.40 | no | R19: Vibration stayed below 1.0 mm/s after the minimum-flow change. (0.38) |
| H2 | Vibration dropped when the discharge valve was opened further | R45 · cue · expert_testimony · disputed: The vibration dropped when the discharge valve opened further. A misaligned coupling doesn't care how far the valve is open. | 0.80 | yes | R19: Vibration stayed below 1.0 mm/s after the minimum-flow change. (0.58) |
| H3 | Flow was only about 110 m³/h, under a third of the 380 m³/h rating | R26 · observation · expert_testimony · active: P-101 was only putting out about 110 m³/h, under a third of its 380 m³/h rating. | 0.67 | yes | R17: Above about 60% of design flow, the vibration fell to 0.9 mm/s. (0.47) |
| H4 | The drive-end bearing might be failing | R57 · hypothesis · expert_testimony · disputed: When I asked for the laser alignment check, I was fairly sure shaft misalignment was causing the vibration—maybe 70 percent. | 0.34 | no | R11: The technician suspected shaft misalignment. (0.44) |
| H5 | Fit a smaller impeller or a variable-speed drive | R31 · alternative · expert_testimony · active: A smaller impeller would have been a proper fix to make P-101 suit the low flow. | 0.62 | near miss | – |
| H6 | Stopped treating it as a mechanical fault and saw it as low-flow recirculation | R58 · turning_point · expert_testimony · disputed: The valve was the point where I stopped treating it as a mechanical fault and started looking at where P-101 was running on its curve. | 0.63 | near miss | – |
| H7 | P-101 could not be taken out of service because the standby pump was under repair | R42 · constraint · expert_testimony · active: P-101 couldn't be taken out of service, so anything that needed a shutdown was out. | 0.72 | yes | – |
| H8 | Vibration below 1.5 mm/s for 24 hours including the overnight low-demand period | R37 · resolution_criterion · expert_testimony · active: After the minimum-flow setpoint was raised, vibration had to stay below 1.5 mm/s for a full 24 hours, including the overnight low-demand period when it had alarmed. | 0.73 | yes | – |
| H9 | Check where the pump runs on its curve before touching the coupling | R51 · reflection · expert_testimony · disputed: Next time I see vibration on a pump, I will check where it is running on its curve before I touch the coupling. | 0.79 | yes | – |
| H10 | Fairly sure, about 70 percent, that it was shaft misalignment at the coupling | R57 · hypothesis · expert_testimony · disputed: When I asked for the laser alignment check, I was fairly sure shaft misalignment was causing the vibration—maybe 70 percent. | 0.69 | yes | – |

## Questions asked

Matched passage: what the synthetic expert answered with, and the items that passage reveals (K = already in the first pass). Check that each passage is a fair answer to its question.

| Round | Q | Gap rule | Question | Answer passage (score) | Selector's reason | Reveals | Records |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | Q1 | missing_cue | What had you noticed about P-101 that led you to run the throttle test at three different flow rates around midday? | flow_meter (0.71) | It says P-101 was producing far below its rated flow and that this low-flow condition led to setting up the throttle test. | H3 | R22, R23, R24, R25, R26 |
| 1 | Q2 | missing_frame | When you asked operations to raise P-101’s minimum-flow setpoint to 60% of design flow, what did you think was causing the high vibration? | reframe (0.53) | It says that after the valve response, you saw the vibration as caused by the pump running too far back on its curve, with recirculation inside the impeller. | H6 | R27, R28, R29, R30 |
| 1 | Q3 | no_alternatives | How did you weigh raising P-101’s minimum-flow setpoint to 60% against any other options you considered at the time? | proper_fix (0.73) | It directly contrasts the shutdown-and-capital options of a smaller impeller or variable-speed drive with raising the minimum-flow setpoint, which could be done that afternoon from the control room. | H5 | R31, R32, R33, R34, R35 |
| 1 | Q4 | missing_section | After operations raised the minimum-flow setpoint, what did you look for to decide the vibration problem was resolved? | done_when (0.50) | It says he judged the problem resolved by checking that vibration stayed below 1.5 mm/s for a full 24 hours, including the overnight low-demand period. | H8 | R36, R37, R38, R39 |
| 1 | Q5 | missing_section | What limits, if any, were you working under when you investigated P-101’s vibration alarm that day? | standby_pump (0.57) | It states the operational limit: P-101 could not be shut down because the standby pump was in the workshop, ruling out anything that required a shutdown. | H7 | R40, R41, R42 |
| 2 | Q6 | missing_cue | What did you notice just before you decided to look at P-101’s flow meter? | valve (0.46) | Just before looking at the flow meter, the vibration dropped from about 2.4 to 1.6 mm/s when the operator opened the discharge valve further. | H2 | R43, R44, R45 |
| 2 | Q7 | untested_hypothesis | After the three-rate throttle test, what evidence, if any, did you have that recirculation inside the impeller was causing the vibration? | throttle_again (0.61) | The test showed vibration fell to 0.9 mm/s above about 60% of design flow, evidence that the vibration tracked operating flow and supported the recirculation explanation. | K3 | R46 |
| 2 | Q8 | missing_cue | What did you notice that first made you look at the bearings as a possible source of the vibration? | alarm_again (0.42) | It says the drive-end bearing velocity rose from 0.8 to 2.4 mm/s over about three hours, the observation that could prompt checking the bearing as a vibration source. | K1 | R47, R48 |
| 2 | Q9 | missing_section | Looking back on the P-101 job, what would you do differently the next time a pump alarms on vibration but can’t be taken out of service? | next_time (0.59) | It states what the speaker would do differently next time: check the pump’s operating point on its curve before touching the coupling. | H9 | R49, R50, R51 |
| 2 | Q10 | unstated_confidence | Before the throttle test, how sure were you that P-101 was running far enough back on its curve for impeller recirculation to be causing the vibration? | *don't recall* (0.63) | No passage states how sure the expert was before the throttle test that low-flow operation and impeller recirculation caused the vibration; the confidence statement concerns alignment instead. | – | – |
| 3 | Q11 | missing_cue | What prompted the team to go ahead with the laser alignment check at 09:00? | how_sure (0.63) | The recently replaced coupling made the expert suspect misalignment, prompting the laser alignment check. | H10 | R52, R53, R54 |
| 3 | Q12 | missing_cue | While you were packing up the alignment kit, what, if anything, told you it was time for the operator to open P-101’s discharge valve further? | valve (0.68) | It says the operator opened the discharge valve further to top up the clear-well. | H2 | R55, R56 |
| 3 | Q13 | unstated_confidence | When you asked for the laser alignment check at 07:00, how sure were you that shaft misalignment was causing the vibration? | how_sure (0.72) | It says he was fairly sure—about 70 percent—that alignment was the cause because the coupling had recently been replaced. | H10 | R57 |
| 3 | Q14 | timeline_gap | How soon after you saw the vibration drop on the readout did you start looking at where P-101 was running on its curve? | reframe (0.48) | It says that after the valve-related vibration drop, you stopped treating it as a mechanical fault and saw the pump as running too far back on its curve. | H6 | R58 |

## Turning points

- Round 1: detector proposed 0 (none), rejected 0.
- Round 2: detector proposed 0 (none), rejected 0.
- Round 3: detector proposed 0 (none), rejected 0.
- R29 · expert_testimony · revised: The technician shifted from looking for a mechanical fault to looking at where the pump was running on its curve. — trigger R28. History: active (initial); revised (revised by R58)
- R58 · expert_testimony · disputed: The valve was the point where I stopped treating it as a mechanical fault and started looking at where P-101 was running on its curve. — trigger R28. History: active (initial); disputed (restates R28 (pair checker: Both records identify the valve as the point when the technician stopped treating the high vibration as a mechanical fault; the new record adds that they then checked where P-101 was running on its curve.))

## Q18: questions the case already answers

- 2 of 14 questions were answered with a passage that only restates the first pass: Q7, Q8.
- 1 got "I don't recall that.": Q10.
- 6 of 14 questions were about gaps on records that answers added: Q6, Q7, Q8, Q10, Q12, Q14. When such a record restates an earlier one (Q16), the question re-asks what the case holds.

## Q16: answer records and the closest earlier record

Every record an answer added, with the most similar record from an earlier input (any item type), what Merge did (disputed as a near-duplicate at ≥ 0.92 or as a restatement by the pair checker, a `revises` link, or a pair-checker `contradicts` link), and the questions later asked on gaps that point at it. Whether a record restates the earlier one is a manual call: no single similarity threshold separates restatements (C2 report).

| Record | Type | Content | Closest earlier record (similarity) | Merge | Later questions on it |
| --- | --- | --- | --- | --- | --- |
| R22 | system_context | One filter bed was out for media replacement. | R6 system_context: The coupling was replaced on 15 February. (0.39) | – | – |
| R23 | situation | Plant demand was low because one filter bed was out. | R18 decision: The technician asked operations to raise P-101's minimum-flow setpoint to 60% of design flow, with excess flow recirculated to the intake well. (0.42) | – | – |
| R24 | system_context | P-101 had been throttled back because plant demand was low. | R2 system_context: P-101 is one of two raw-water pumps that feed the plant from the intake well. (0.54) | – | – |
| R25 | action | I looked at the flow meter. | R16 action: The team ran a throttle test at three different flow rates, recording vibration at each rate. (0.46) | – | Q6 |
| R26 | observation | P-101 was only putting out about 110 m³/h, under a third of its 380 m³/h rating. | R5 system_context: P-101 is rated at 380 m³/h. (0.87) | – | – |
| R27 | action | The technician was working through the bearings as a possible source of the vibration. | R11 hypothesis: The technician suspected shaft misalignment. (0.66) | – | Q8 |
| R28 | cue | The valve was the point where the technician stopped treating the high vibration as a mechanical fault. | R10 cue: The technician focused on the fact that the coupling had just been replaced. (0.54) | – | – |
| R29 | turning_point | The technician shifted from looking for a mechanical fault to looking at where the pump was running on its curve. | R11 hypothesis: The technician suspected shaft misalignment. (0.55) | – | Q14 |
| R30 | hypothesis | The technician thought the high vibration came from the pump running too far back on its curve, with recirculation inside the impeller. | R11 hypothesis: The technician suspected shaft misalignment. (0.53) | – | Q7, Q10 |
| R31 | alternative | A smaller impeller would have been a proper fix to make P-101 suit the low flow. | R26 observation: P-101 was only putting out about 110 m³/h, under a third of its 380 m³/h rating. (0.58) | – | – |
| R32 | alternative | A variable-speed drive would have been a proper fix to make P-101 suit the low flow. | R18 decision: The technician asked operations to raise P-101's minimum-flow setpoint to 60% of design flow, with excess flow recirculated to the intake well. (0.61) | – | – |
| R33 | constraint | Both the smaller impeller and the variable-speed drive would have required shutting down P-101. | R24 system_context: P-101 had been throttled back because plant demand was low. (0.59) | – | – |
| R34 | constraint | Both the smaller impeller and the variable-speed drive would have required a capital request. | R30 hypothesis: The technician thought the high vibration came from the pump running too far back on its curve, with recirculation inside the impeller. (0.45) | – | – |
| R35 | observation | Raising the minimum-flow setpoint and recirculating to the intake well could be done from the control room that afternoon. | R18 decision: The technician asked operations to raise P-101's minimum-flow setpoint to 60% of design flow, with excess flow recirculated to the intake well. (0.72) | – | – |
| R36 | observation | The vibration had alarmed during the overnight low-demand period. | R20 outcome: The vibration alarm cleared. (0.62) | disputed: restates R9 (pair checker: Both records describe a vibration alarm on P-101 during the overnight period; the new record gives a broader time window.) | – |
| R37 | resolution_criterion | After the minimum-flow setpoint was raised, vibration had to stay below 1.5 mm/s for a full 24 hours, including the overnight low-demand period when it had alarmed. | R19 observation: Vibration stayed below 1.0 mm/s after the minimum-flow change. (0.72) | – | – |
| R38 | observation | Vibration stayed below 1.0 mm/s through the 24-hour check, including the overnight low-demand period. | R19 observation: Vibration stayed below 1.0 mm/s after the minimum-flow change. (0.76) | disputed: restates R19 (pair checker: Both report vibration below 1.0 mm/s after the minimum-flow change; the new record adds that it remained so through the 24-hour check, including overnight low demand.) | – |
| R39 | action | The technician closed the job. | R10 cue: The technician focused on the fact that the coupling had just been replaced. (0.57) | – | – |
| R40 | system_context | The standby pump, P-102, was in the workshop for a mechanical seal repair. | R2 system_context: P-101 is one of two raw-water pumps that feed the plant from the intake well. (0.59) | – | – |
| R41 | system_context | P-101 was the only raw-water pump available. | R2 system_context: P-101 is one of two raw-water pumps that feed the plant from the intake well. (0.80) | – | – |
| R42 | constraint | P-101 couldn't be taken out of service, so anything that needed a shutdown was out. | R33 constraint: Both the smaller impeller and the variable-speed drive would have required shutting down P-101. (0.63) | – | – |
| R43 | action | An operator opened P-101’s discharge valve a bit more to top up the clear-well while we were packing up the alignment kit. | R18 decision: The technician asked operations to raise P-101's minimum-flow setpoint to 60% of design flow, with excess flow recirculated to the intake well. (0.61) | – | Q12 |
| R44 | observation | I was still watching the vibration readout when it dropped from about 2.4 to 1.6 mm/s within a minute. | R19 observation: Vibration stayed below 1.0 mm/s after the minimum-flow change. (0.70) | – | – |
| R45 | cue | The vibration dropped when the discharge valve opened further. A misaligned coupling doesn't care how far the valve is open. | R28 cue: The valve was the point where the technician stopped treating the high vibration as a mechanical fault. (0.58) | disputed: restates R28 (pair checker: Both describe the valve response as the clue that led the technician to stop treating the vibration as a mechanical fault; the new record adds the specific observation and reasoning.) | – |
| R46 | evidence | The technician pointed to the drop in vibration to 0.9 above about 60 percent of design flow in the three-rate throttle test. | R16 action: The team ran a throttle test at three different flow rates, recording vibration at each rate. (0.75) | disputed: restates R16 (pair checker: Both refer to the three-rate throttle test; the new record adds the observed vibration drop above about 60% of design flow.) | – |
| R47 | observation | The drive-end bearing velocity had gone from 0.8 to 2.4 millimetres per second over about three hours. | R8 observation: Velocity at the drive-end bearing had risen from 0.8 mm/s to 2.4 mm/s over about three hours. (0.93) | disputed: near-duplicate of R8 | – |
| R48 | observation | The alarm came in at about two in the morning. | R36 observation: The vibration had alarmed during the overnight low-demand period. (0.52) | disputed: restates R9 (pair checker: Both records describe the P-101 vibration alarm arriving at about 02:00.) | – |
| R49 | observation | The flow meter reading was there all along. | R25 action: I looked at the flow meter. (0.70) | – | – |
| R50 | reflection | I lost most of a morning on alignment. | R13 action: The team performed the laser alignment check at 09:00. (0.50) | disputed: restates R13 (pair checker: Both records concern the team’s alignment work; the new record adds that it took up most of the morning.) | – |
| R51 | reflection | Next time I see vibration on a pump, I will check where it is running on its curve before I touch the coupling. | R29 turning_point: The technician shifted from looking for a mechanical fault to looking at where the pump was running on its curve. (0.64) | disputed: restates R29 (pair checker: Both describe prioritizing the pump’s operating point on its curve over investigating or adjusting mechanical components such as the coupling.) | – |
| R52 | cue | The coupling had been replaced only two weeks before. | R6 system_context: The coupling was replaced on 15 February. (0.76) | disputed: restates R6 (pair checker: Both say the coupling had been replaced; the new record gives the timing as two weeks before its reference event.) | – |
| R53 | hypothesis | The technician was fairly sure it was alignment, maybe 70 percent. | R11 hypothesis: The technician suspected shaft misalignment. (0.68) | – | – |
| R54 | outcome | After the alignment came back fine, the technician wasn't sure of anything for a while. | R11 hypothesis: The technician suspected shaft misalignment. (0.69) | revises R53 | – |
| R55 | action | The technician was still watching the vibration readout as the operator opened P-101’s discharge valve further. | R43 action: An operator opened P-101’s discharge valve a bit more to top up the clear-well while we were packing up the alignment kit. (0.76) | disputed: restates R43 (pair checker: Both describe the operator opening P-101’s discharge valve further; the new record adds that the technician was watching the vibration readout.) | – |
| R56 | observation | The vibration readout dropped from about 2.4 to 1.6 mm/s within a minute of the operator opening the discharge valve further. | R44 observation: I was still watching the vibration readout when it dropped from about 2.4 to 1.6 mm/s within a minute. (0.79) | disputed: restates R44 (pair checker: Both describe the readout dropping from about 2.4 to 1.6 mm/s within a minute; the new record adds that this was within a minute of the discharge valve being opened further.) | – |
| R57 | hypothesis | When I asked for the laser alignment check, I was fairly sure shaft misalignment was causing the vibration—maybe 70 percent. | R53 hypothesis: The technician was fairly sure it was alignment, maybe 70 percent. (0.71) | disputed: restates R53 (pair checker: Both records express about 70% confidence that alignment or shaft misalignment was causing the vibration.) | – |
| R58 | turning_point | The valve was the point where I stopped treating it as a mechanical fault and started looking at where P-101 was running on its curve. | R28 cue: The valve was the point where the technician stopped treating the high vibration as a mechanical fault. (0.72) | disputed: restates R28 (pair checker: Both records identify the valve as the point when the technician stopped treating the high vibration as a mechanical fault; the new record adds that they then checked where P-101 was running on its curve.) | – |

## Gaps after each round

| Round | Open | Asked | Answered |
| --- | --- | --- | --- |
| R0 | 12 | 0 | 0 |
| R1 | 16 | 0 | 5 |
| R2 | 12 | 0 | 10 |
| R3 | 10 | 0 | 14 |

Open after the last round, by rule: timeline_gap 9, untested_hypothesis 1

## Tokens and cost

Prices are third-party figures, unverified (see `models.yaml`).

| Round | Agent | Calls | Input tokens | Output tokens | USD |
| --- | --- | --- | --- | --- | --- |
| R0 | capture.extractor | 1 | 2355 | 3549 | 0.0360 |
| R0 | capture.summarizer | 1 | 1267 | 499 | 0.0004 |
| R0 | embeddings | 1 | 360 | 0 | 0.0000 |
| R0 | harness.embeddings | 1 | 143 | 0 | 0.0000 |
| R0 | **round total** | | | | **0.0364** |
| R1 | capture.extractor | 5 | 12728 | 4020 | 0.0478 |
| R1 | capture.pair_checker | 39 | 14128 | 3346 | 0.0031 |
| R1 | capture.question_writer | 1 | 4413 | 368 | 0.0125 |
| R1 | capture.summarizer | 5 | 11365 | 3637 | 0.0030 |
| R1 | capture.turning_point_detector | 1 | 1580 | 14 | 0.0033 |
| R1 | embeddings | 5 | 401 | 0 | 0.0000 |
| R1 | harness.embeddings | 6 | 271 | 0 | 0.0000 |
| R1 | harness.passage_selector | 5 | 5737 | 704 | 0.0009 |
| R1 | **round total** | | | | **0.0706** |
| R2 | capture.extractor | 5 | 12989 | 1786 | 0.0260 |
| R2 | capture.pair_checker | 12 | 4481 | 1515 | 0.0012 |
| R2 | capture.question_writer | 1 | 7485 | 450 | 0.0195 |
| R2 | capture.summarizer | 5 | 16304 | 4366 | 0.0035 |
| R2 | capture.turning_point_detector | 1 | 2187 | 43 | 0.0048 |
| R2 | embeddings | 4 | 232 | 0 | 0.0000 |
| R2 | harness.embeddings | 6 | 274 | 0 | 0.0000 |
| R2 | harness.passage_selector | 5 | 5741 | 990 | 0.0011 |
| R2 | **round total** | | | | **0.0561** |
| R3 | capture.extractor | 4 | 10668 | 2024 | 0.0273 |
| R3 | capture.pair_checker | 9 | 3266 | 970 | 0.0008 |
| R3 | capture.question_writer | 1 | 6106 | 509 | 0.0173 |
| R3 | capture.summarizer | 4 | 14322 | 4015 | 0.0034 |
| R3 | capture.turning_point_detector | 1 | 2688 | 14 | 0.0055 |
| R3 | embeddings | 4 | 168 | 0 | 0.0000 |
| R3 | harness.embeddings | 5 | 247 | 0 | 0.0000 |
| R3 | harness.passage_selector | 4 | 4592 | 937 | 0.0008 |
| R3 | **round total** | | | | **0.0552** |

**Total: $0.2182** for 14 questions. R0 is the first-pass ingest. `harness.*` rows are the measuring instrument (passage matching, answer key), not the system.
