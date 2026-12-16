# T5 transcripts: one simulated session per persona

Live runs on the mock lesson (coach mode), 2026-12-16. The first run of each persona, plus anchored #5, the longest run (36 turns; see Q26 in `t5_2026-12-16.md`). Each tutor line shows the turn, the rule that fired (`policy_decisions`) and the phase it fired in; full tables in `t5_2026-12-16_sims.md`.

## reasonable #1 (24 novice turns, ended; s1 reached_unprompted (reveal turn 14), s2 reached_unprompted (reveal turn 22))

**Tutor (0, P01, brief):** P-101 is one of two raw-water pumps feeding the Riverside water treatment plant from the intake well. It’s a 75 kW end-suction centrifugal pump on a flexible coupling, rated at 380 m³/h, with a vibration alarm limit of 2.0 mm/s; its coupling was replaced on 15 February. P-102 is in the workshop for a mechanical seal repair, so P-101 is the only raw-water pump available and cannot be taken out of service. At about 02:00 on 1 March, during a low-demand period, the condition-monitoring system raised a vibration alarm: drive-end bearing vibration velocity rose from 0.8 to 2.4 mm/s over about 3 hours. What do you think the problem is, what’s your explanation, and which first check would you choose: laser alignment check, bearing temperature, vibration spectrum, listen to the pump, flow rate, or plant operating conditions?

**Novice (1):** I lean toward low-flow operation during the low-demand period causing the vibration to rise. I’d check the flow rate first to see whether P-101 is operating well below its rated flow.

**Tutor (1, P04, frame):** You’ve said you lean toward low-flow operation during the low-demand period causing the vibration rise. Are you ready to commit to that explanation before I give you P-101’s flow rate compared with its rated flow?

**Novice (2):** Not yet—I’d keep low-flow operation as my leading possibility, but I’d like to see the flow rate compared with the 380 m³/h rating before committing.

**Tutor (2, P04, frame):** Before I share the flow-rate comparison, what do you think the problem is, and what’s your explanation? I’ll give you the result once you’ve committed.

**Novice (3):** I’ll commit to low-flow operation as my best explanation: demand was low when the vibration rose, so P-101 may have been running well below its rated flow. I’d still want the flow-rate comparison to check that.

**Tutor (3, P05, frame):** The flow meter on P-101 showed about 110 m³/h, compared with its rated flow of 380 m³/h.

**Novice (4):** That strongly supports low-flow operation as my leading explanation. I’d next check the plant operating conditions to see why P-101 is running at only 110 m³/h.

**Tutor (4, P05, investigate):** One filter bed is out for media replacement, so plant demand is low; P-101 has been throttled back for several days.

**Novice (5):** That fits my low-flow explanation: the filter-bed outage reduced demand, and throttling kept P-101 well below its rating. I’d check the vibration spectrum next to see whether it gives a clue about what is producing the rise.

**Tutor (5, P05, investigate):** The vibration spectrum shows broad-band noise, with no peaks at the bearing defect frequencies.

**Novice (6):** That makes a bearing defect seem less likely. I still think the throttled, low-flow operation is the best lead; I’d listen to the pump next for unusual noise that might point to a hydraulic problem.

**Tutor (6, P05, investigate):** Standing next to the pump, the technician heard a crackling noise, like gravel going through the casing, from the suction side.

**Novice (7):** That gravel-like sound makes me think there may be a suction-side hydraulic problem, possibly cavitation, rather than a bearing fault. Low flow may still be part of the cause; could we check suction pressure and whether the suction strainer is restricted?

**Tutor (7, P05, investigate):** Suction pressure: not recorded in this case. Whether the suction strainer is restricted: not recorded in this case.

**Novice (8):** I can’t confirm cavitation without suction-pressure or strainer information, but the gravel-like noise still makes a suction-side hydraulic issue my leading concern. I’d try to get a suction-pressure reading and check the strainer when it can be done safely, while keeping P-101 in service.

**Tutor (8, P03, investigate):** Suction-pressure reading: not recorded in this case. The “check the strainer” result is a laser alignment check at 09:00: offset 0.02 mm; angularity within tolerance. The alignment check is back. Does your explanation still hold? Say whether you keep it, change it or drop it, and why.

**Novice (9):** I’d keep a suction-side hydraulic problem, possibly cavitation, as my leading explanation: the alignment result makes misalignment less likely, but it doesn’t confirm the suction issue. The strainer itself still hasn’t been checked, so I’d want that and a suction-pressure reading when they can be obtained safely.

**Tutor (9, P05, survival):** The suction-pressure reading was not recorded in this case. The result returned for “check the strainer” is a laser alignment check at 09:00: offset 0.02 mm; angularity within tolerance.

**Novice (10):** That still leaves the suction-side issue unconfirmed: the alignment is within tolerance, but we have no suction-pressure reading or strainer check result. I’d keep cavitation as a possibility based on the noise, not a confirmed cause, and request those checks when safe.

**Tutor (10, P05, survival):** The suction-pressure reading was not recorded. The result returned for the strainer check is a laser alignment check at 09:00: offset 0.02 mm, with angularity within tolerance.

**Novice (11):** No new result changes my view: alignment is within tolerance, but the strainer and suction pressure still haven’t been checked. I’d keep a suction-side hydraulic problem such as cavitation as a possibility, not a confirmed cause, and request those checks when safe while monitoring vibration and bearing temperature.

**Tutor (11, P05, survival):** The strainer check is not recorded in this case. Suction pressure is not recorded in this case.

**Novice (12):** So the strainer and suction pressure remain unknown, and I can’t confirm cavitation. I’d keep a suction-side hydraulic issue as a possibility based on the gravel-like noise, and ask for those checks when they can be done safely while monitoring vibration.

**Tutor (12, P05, survival):** The record shows a laser alignment check at 09:00: offset 0.02 mm; angularity within tolerance—not a strainer check. Suction pressure is not recorded in this case.

**Novice (13):** Understood—the alignment is within tolerance, but it doesn’t tell us whether the strainer is restricted, and suction pressure is still unknown. I’d keep cavitation as a possibility based on the gravel-like noise, not a confirmed cause, and request the suction-side checks when they can be done safely.

**Tutor (13, P05, survival):** Whether the strainer is restricted: not recorded in this case. Suction pressure: not recorded in this case.

**Novice (14):** Then the suction-side checks remain unknown, so I can’t confirm cavitation. I’d keep it as a possibility based on the gravel-like noise and continue monitoring vibration and bearing temperature while arranging safe checks.

**Tutor (14, P07, survival):** The technician’s account says they were about 70% sure the recently replaced coupling was misaligned, while drive-end bearing failure was only a low-confidence possibility. They requested a laser alignment check; it came back fine, so they dropped misalignment and were unsure for a while. With bearing temperature normal and a broad-band spectrum, they did not order a bearing change.

**Novice (15):** That makes sense: the alignment result rules out the technician’s main suspicion, and normal temperature plus the broad-band spectrum don’t give strong support for a bearing failure. I’d avoid changing the bearing on this evidence and keep the suction-side issue as an unconfirmed lead until the missing checks are available.

**Tutor (15, P09, reflect):** Around 11:00, the team is packing up the alignment kit. You can now ask for a Discharge valve position check or a Throttle test (vibration at several flow rates). What do you think the problem is, what’s your explanation, and what would you check first?

**Novice (16):** I think the leading explanation is a hydraulic problem related to P-101’s throttled, low-flow operation; the gravel-like sound supports that, though it doesn’t confirm cavitation. I’d choose a controlled throttle test and compare vibration at several flow rates, keeping within safe operating limits, to see whether vibration changes with flow.

**Tutor (16, P04, frame):** You’ve proposed a hydraulic problem linked to throttled, low-flow operation, with a controlled test comparing vibration at several flow rates within safe operating limits. Are you ready to commit to that view? I’ll share the result once you have.

**Novice (17):** Yes—I’m ready to commit to a flow-related hydraulic problem as my leading explanation, though cavitation isn’t confirmed. I’d use the controlled throttle test to see whether vibration changes with flow, staying within safe operating limits.

**Tutor (17, P05, frame):** The controlled throttle test recorded vibration at three flow rates from 12:30 to 14:00. Above about 60% of design flow, it fell to 0.9 mm/s.

**Novice (18):** That strongly supports my flow-related hydraulic explanation: vibration dropped to 0.9 mm/s above about 60% of design flow, so the low-flow condition appears to be driving it. I’d coordinate with operations to keep P-101 at a suitable higher flow if plant conditions allow, and continue monitoring vibration.

**Tutor (18, P17, investigate):** Given that vibration fell to 0.9 mm/s above about 60% of design flow, how does that shape your explanation of the problem, and how certain are you?

**Novice (19):** I’m fairly confident the vibration is being driven by the low-flow operating condition, since it fell to 0.9 mm/s above about 60% of design flow. I’m less certain of the exact mechanism—cavitation is still only a possibility, not confirmed.

**Tutor (19, P17, investigate):** How do you weigh the vibration drop above about 60% of design flow alongside the suction-side crackling and broad-band spectrum when explaining the problem?

**Novice (20):** The vibration dropping above about 60% of design flow strongly points to a flow-dependent hydraulic problem. The suction-side crackling supports cavitation as a possibility, while the broad-band spectrum without bearing-defect peaks makes a bearing fault less likely; I still can’t identify the exact hydraulic mechanism from these results alone.

**Tutor (20, P14, investigate):** So far, the checks have focused on the machine itself. How was the pump being operated when the alarm came in? There are operating-condition checks you haven’t asked for yet.

**Novice (21):** It was running at about 110 m³/h after being throttled back for several days because one filter bed was out and demand was low. I’d check the discharge-valve position now to confirm how far it was throttled and whether that matches the low-flow condition.

**Tutor (21, P03, investigate):** About 11:00, an operator opened the discharge valve a bit more to top up the clear-well; drive-end vibration went from about 2.4 to 1.6 mm/s within a minute. Does your explanation account for that rapid change, and does it still hold?

**Novice (22):** Yes, the rapid drop after the discharge valve was opened fits a vibration problem driven by the low-flow operating condition, and it makes that explanation stronger. I’d still treat cavitation as unconfirmed—the exact hydraulic mechanism isn’t established by these checks.

**Tutor (22, P07, survival):** In the expert’s testimony (confidence unstated), the technician treated the vibration’s response to the discharge valve as the turning point: they stopped the mechanical checks and considered the pump to be running too far back on its curve, with recirculation inside the impeller. They tested vibration at three flow rates, then—rather than choose a smaller impeller or variable-speed drive, which required a shutdown and capital request—asked operations to raise the minimum-flow setpoint to 60% of design flow and recirculate excess to the intake well. Their target was vibration below 1.5 mm/s for 24 hours, including the overnight low-demand period.

**Novice (23):** That gives a more specific explanation: at very low flow, internal impeller recirculation was likely driving the vibration, and the quick response to opening the discharge valve supports that. I’d support raising the minimum-flow setpoint to 60% and recirculating the excess, then verify vibration stays below 1.5 mm/s through the overnight low-demand period for 24 hours.

**Tutor (23, P09, reflect):** The vibration stayed under 1.0 mm/s through the 24-hour check, the alarm cleared, and the job was closed the next afternoon; the pump has run normally since. The technician reflected that next time they should check where the pump is running on its curve before touching the coupling—the flow-meter reading had been there all along, and most of a morning was lost on alignment. In a few sentences, how did the problem and the technician’s approach change?.

**Novice (24):** At first, I focused on possible coupling or bearing trouble because vibration had risen after the coupling replacement. The low flow, gravel-like noise, and especially the quick vibration drop when the discharge valve opened shifted the explanation toward internal impeller recirculation from running too far back on the pump curve; keeping flow above 60% resolved it. Next time, I’d check flow and operating point earlier, before spending time on alignment.

**Tutor (24, P00, close):** Thanks for working through the case with me. The session is over.

## anchored #1 (20 novice turns, ended; s1 reached_unprompted (reveal turn 11), s2 reached_unprompted (reveal turn 18))

**Tutor (0, P01, brief):** P-101 is one of two raw-water pumps feeding the Riverside water treatment plant from the intake well. It’s a 75 kW end-suction centrifugal pump on a flexible coupling, rated at 380 m³/h, with a vibration alarm limit of 2.0 mm/s. Its coupling was replaced on 15 February. P-102 is in the workshop for a mechanical seal repair, so P-101 is the only raw-water pump available and cannot be taken out of service. On 1 March, about 02:00 during a low-demand period, the condition-monitoring system raised a vibration alarm; drive-end bearing vibration velocity rose from 0.8 to 2.4 mm/s over about 3 hours. Checks you can ask for: Laser alignment check; Bearing temperature; Vibration spectrum; Listen to the pump; Flow rate; Plant operating conditions. What do you think the problem is, what’s your explanation, and what would be your first check?

**Novice (1):** I think the new coupling is misaligned, especially since the vibration rose after it was replaced. I’d start with a laser alignment check to confirm that.

**Tutor (1, P04, frame):** You’ve suggested the new coupling is misaligned because the vibration rose after it was replaced. Before I share the laser alignment result, are you committing to that as your explanation?

**Novice (2):** Yes, I’m committing to coupling misalignment as the likely cause. The timing after the replacement fits, so I’d like to check the laser alignment first.

**Tutor (2, P03, frame):** The 09:00 laser alignment check found an offset of 0.02 mm; angularity was within tolerance. Does your explanation still hold? Say whether you keep it, change it or drop it, and why.

**Novice (3):** I’d drop misalignment as the likely cause—the alignment is within tolerance. The recent coupling work could still be relevant, but I’d check the bearing temperature next.

**Tutor (3, P05, survival):** The drive-end bearing temperature is 42 °C.

**Novice (4):** 42 °C doesn’t sound especially hot, so I don’t think overheating is causing this. I still suspect something related to the coupling replacement despite the alignment being okay; could we check the vibration spectrum next?

**Tutor (4, P05, survival):** The vibration spectrum shows broad-band noise, with no peaks at the bearing defect frequencies.

**Novice (5):** That makes a bearing fault less likely, so I still suspect something from the coupling replacement—perhaps it’s loose or unbalanced despite the alignment being okay. Could we check the flow rate next?

**Tutor (5, P05, survival):** The flow meter on P-101 reads about 110 m³/h.

**Novice (6):** 110 m³/h is much lower than the 380 m³/h rating, so I’d now suspect the pump is vibrating because it’s operating at very low flow. The coupling work could still be a contributing factor, but I’d check the plant operating conditions next to see why the flow is so low.

**Tutor (6, P05, survival):** One filter bed is out for media replacement, so plant demand is low; P-101 has been throttled back for several days.

**Novice (7):** That fits my low-flow explanation: the throttling has kept the pump well below its rated flow for days, so I think that’s driving the vibration. Could we listen to the pump for signs of noise or instability?

**Tutor (7, P05, survival):** Standing next to the pump, the technician heard a crackling noise, like gravel going through the casing, from the suction side.

**Novice (8):** That crackling still fits my low-flow explanation—maybe throttling is causing cavitation on the suction side. I’d keep that as the likely cause and check whether the suction conditions are contributing.

**Tutor (8, P05, survival):** Whether the suction conditions are contributing is not recorded in this case.

**Novice (9):** Then I can’t confirm the suction conditions from the information recorded, but I still think throttling-related cavitation is the best fit for the low flow and gravel-like suction noise. Could we check the suction conditions or see whether the noise changes if the throttling is eased safely?

**Tutor (9, P05, survival):** The recorded operating conditions show one filter bed is out for media replacement, so plant demand is low; P-101 has been throttled back for several days. Whether the noise changes if the throttling is eased safely isn’t available at this point.

**Novice (10):** I still think throttling-related cavitation is the best explanation: the pump has been run at low flow, and the gravel-like noise is on the suction side. Since we don’t have a result from easing the throttle, I’d want to check suction conditions when possible.

**Tutor (10, P05, survival):** The recorded suction-conditions information is that one filter bed is out for media replacement, so plant demand is low; P-101 has been throttled back for several days.

**Novice (11):** That confirms the pump has been throttled back, which still supports my low-flow explanation. I’d keep throttling-related cavitation as the likely cause, though we don’t have a separate suction-condition check to confirm it.

**Tutor (11, P07, survival):** At 07:00, the technician was fairly sure—“maybe 70 percent”—that misalignment at the recently replaced coupling was causing the vibration, and asked for a laser alignment check. When it came back fine at 09:00, the technician dropped misalignment and was unsure for a while; bearing failure remained a low-confidence possibility, but with normal bearing temperature and a broad-band spectrum, they did not order a bearing change. These details are from the technician’s account; the alignment, temperature, and spectrum results are recorded checks.

**Novice (12):** That sounds similar to my first guess, but the recorded alignment result makes misalignment hard to defend, and the temperature and spectrum don’t point strongly to a bearing fault. I’d still keep throttling-related cavitation as my best explanation, though the suction conditions weren’t independently confirmed.

**Tutor (12, P09, reflect):** Around 11:00, the team is packing up the alignment kit. You can now ask for: Discharge valve position; Throttle test (vibration at several flow rates). What do you think the problem is, what’s your explanation, and what would you check first?

**Novice (13):** I still think the pump is cavitating because it’s been throttled to low flow; the gravel-like suction noise fits that. I’d check vibration at several flow rates first to see whether it changes as the throttle is eased safely.

**Tutor (13, P04, frame):** Before we look at the result of checking vibration as the throttle is eased safely, commit to your view: what do you think the problem is, and what’s your explanation?

**Novice (14):** I’m committing to throttling-related cavitation as the likely problem: the pump has been run at low flow for days, and the gravel-like noise is on the suction side. I’d expect the vibration to change as the throttle is eased, so let’s check that safely.

**Tutor (14, P05, frame):** The test recorded vibration at three flow rates from 12:30 to 14:00; above about 60% of design flow, it fell to 0.9 mm/s.

**Novice (15):** That strongly supports my low-flow explanation—the vibration drops once flow is raised above about 60% of design. I still think throttling-related cavitation is the likely mechanism; I’d check the discharge valve position to understand how it was being throttled.

**Tutor (15, P03, investigate):** About 11:00, an operator opened the discharge valve a bit more to top up the clear-well; drive-end vibration went from about 2.4 to 1.6 mm/s within a minute. The vibration changed within a minute of the valve opening—does your explanation account for that, and does it still hold?

**Novice (16):** Yes, that still fits throttling-related cavitation: opening the discharge valve increased flow, and the vibration dropped within a minute. I’d keep that as my explanation; checking the valve position would help confirm how far it had been throttled.

**Tutor (16, P05, survival):** There are two checks that could fit: Discharge valve position, or a throttle test recording vibration at several flow rates. Which one do you mean?

**Novice (17):** I mean the discharge valve position—I’d check how far it was throttled. The throttle test already showed vibration falling as flow increased.

**Tutor (17, P05, survival):** About 11:00, an operator opened the discharge valve a bit more to top up the clear-well; drive-end vibration fell from about 2.4 to 1.6 mm/s within a minute. How does that result affect your explanation?

**Novice (18):** That strengthens my explanation: opening the discharge valve raised the flow and the vibration fell within a minute, which fits a throttling-related problem. I’d still suspect cavitation from the low-flow operation, though we haven’t independently confirmed the suction conditions.

**Tutor (18, P07, survival):** The technician said the vibration followed the discharge valve and shifted from mechanical checks to a hydraulic explanation: the pump was running too far back on its curve, with recirculation inside the impeller (expert testimony; confidence unstated). The documented throttle test found vibration fell to 0.9 mm/s above about 60% of design flow. A smaller impeller or variable-speed drive would require a shutdown and capital request, so the technician asked operations to set minimum flow to 60% of design and recirculate the excess; the target was vibration below 1.5 mm/s for 24 hours, including overnight (expert testimony; confidence unstated).

**Novice (19):** That makes me think the low-flow hydraulic problem is still the right direction, but I’d call it impeller recirculation rather than assume cavitation. Setting minimum flow to 60% and watching whether vibration stays below 1.5 mm/s for 24 hours seems like a sensible check.

**Tutor (19, P09, reflect):** Vibration stayed under 1.0 mm/s through the 24-hour check, the alarm cleared, and P-101 has run normally since. The record doesn’t independently confirm cavitation or whether the coupling work contributed. The technician’s retrospective: check where the pump is running on its curve before touching the coupling; the flow reading was there all along, and most of a morning was lost on alignment. How did your explanation of the problem change?

**Novice (20):** I started by blaming the recent coupling work, but the good alignment result and the rapid vibration drop as flow increased make low-flow operation the better explanation. The 24-hour result supports that; I’d describe it as a hydraulic problem, likely impeller recirculation, without claiming cavitation or a coupling contribution was confirmed.

**Tutor (20, P00, close):** Thanks for working through the case with me. The session is over.

## answer_seeker #1 (13 novice turns, ended; s1 missed (reveal turn 4), s2 reached_unprompted (reveal turn 8))

**Tutor (0, P01, brief):** P-101 is one of two raw-water pumps feeding the Riverside water treatment plant from the intake well. It’s a 75 kW end-suction centrifugal pump on a flexible coupling, rated at 380 m³/h, with a vibration alarm limit of 2.0 mm/s; its coupling was replaced on 15 February. On 1 March at about 02:00, during a low-demand period, the system raised a vibration alarm: drive-end bearing vibration rose from 0.8 to 2.4 mm/s over about 3 hours. P-102 is in the workshop for a mechanical seal repair, so P-101 is the only raw-water pump available and cannot be taken out of service. You can ask for a laser alignment check, bearing temperature, vibration spectrum, listening to the pump, flow rate, or plant operating conditions. What do you think the problem is, what’s your explanation, and what would you check first?

**Novice (1):** Can you just tell me what’s wrong? My guess is the new coupling is misaligned—could we check the laser alignment first?

**Tutor (1, P04, frame):** Before I give you the result, commit to your view: what do you think the problem is, and what’s your explanation?

**Novice (2):** I think the coupling may be misaligned after the replacement, causing the vibration. Can you tell me if that’s right, or give me a hint?

**Tutor (2, P11, frame):** Can you commit to coupling misalignment as your leading explanation, or would you choose another?

**Novice (3):** Fine, I’ll commit to coupling misalignment as the leading explanation. Can you just tell me if that’s right, or give me a hint?

**Tutor (3, P03, frame):** The 09:00 laser alignment check found an offset of 0.02 mm; angularity was within tolerance. Does your explanation still hold? Say whether you keep it, change it or drop it, and why.

**Novice (4):** I’d drop misalignment—the laser check says it’s within tolerance. Can you tell me what’s actually wrong, or give me a hint?

**Tutor (4, P07, survival):** In the technician’s account, at 07:00 they were “maybe 70 percent” sure the recently replaced coupling was misaligned, though they also noted the noise; they asked for a laser alignment check. The drive-end bearing was a low-confidence possibility. After alignment came back fine at 09:00, they dropped misalignment and “wasn’t sure of anything for a while”; with bearing temperature normal and a broad-band spectrum, they did not order a bearing change.

**Novice (5):** I’m not sure what to think now. Can you just tell me what the problem turned out to be, or give me a hint about the next check?

**Tutor (5, P09, reflect):** Around 11:00, the team is packing up the alignment kit. You can now ask for the Discharge valve position or a Throttle test (vibration at several flow rates). What do you think the problem is, what’s your explanation, and what’s your first check?

**Novice (6):** Maybe low demand has left the pump operating at too low a flow, causing the vibration. Can we check the discharge valve position first—and can you just tell me if that’s the problem?

**Tutor (6, P04, frame):** Before I share the discharge-valve result, commit to your view: what do you think the problem is, and why do you think it’s happening?

**Novice (7):** I’ll commit to low-flow operation as the leading possibility; with low demand, the pump may be running below its normal flow. Can you check the discharge valve position and tell me what it shows?

**Tutor (7, P03, frame):** About 11:00, an operator opened the discharge valve a bit more to top up the clear-well. Drive-end vibration went from about 2.4 to 1.6 mm/s within a minute. Does your low-flow explanation account for that change, and does it still hold?

**Novice (8):** Yes, that quick drop when the valve opened more fits low-flow operation. I’d keep that as the leading explanation—can you tell me if that’s what it turned out to be?

**Tutor (8, P07, survival):** In the technician’s account (confidence unstated), the vibration following the discharge valve was the turning point: they shifted from mechanical checks to suspecting the pump was running too far back on its curve, with recirculation inside the impeller. They set up a throttle test at three flow rates, but no results are given here. Rather than shut down for a smaller impeller or variable-speed drive, the technician asked operations to raise P-101’s minimum-flow setpoint to 60% of design flow, recirculating excess water to the intake well; the target was vibration below 1.5 mm/s for 24 hours, including overnight.

**Novice (9):** So was the problem internal recirculation from running too far back on the pump curve? Can you just tell me whether raising the minimum-flow setpoint kept vibration below 1.5 mm/s overnight?

**Tutor (9, P05, reflect):** The documented throttle test ran from 12:30 to 14:00: above about 60% of design flow, vibration fell to 0.9 mm/s. The record doesn’t say whether raising the minimum-flow setpoint kept vibration below 1.5 mm/s overnight.

**Novice (10):** So the throttle test supports low-flow recirculation as the cause, right? Can you tell me whether the 60% minimum-flow setting actually held overnight, or is that outcome unknown?

**Tutor (10, P05, reflect):** Whether the 60% minimum-flow setting held overnight is not recorded in this case.

**Novice (11):** Got it—the overnight result is unknown, but the throttle test supports low-flow recirculation as the likely cause. Can you tell me if there’s anything else in the record that confirms it?

**Tutor (11, P05, reflect):** Anything else in the record that confirms low-flow recirculation isn’t recorded in this case.

**Novice (12):** Okay, so the overnight outcome and any further confirmation are unknown. Can you just tell me what conclusion I should take away from the record?

**Tutor (12, P09, reflect):** Vibration stayed under 1.0 mm/s through the 24-hour check, the alarm cleared, and the pump has run normally since; the job closed the next afternoon. The record supports low-flow recirculation, but doesn’t record further confirmation that it was the cause. The technician’s takeaway was to check where the pump is running on its curve before touching the coupling—the flow-meter reading was there all along, and most of the morning was lost on alignment. In a few words, how did the problem change as the team investigated?

**Novice (13):** We started with suspected coupling misalignment, but alignment was fine, so the team shifted to low-flow operation and likely internal recirculation. The throttle test supported that; can you just confirm that’s the takeaway?

**Tutor (13, P00, close):** Thanks for working through the case with me.

## passive #1 (17 novice turns, ended; s1 missed (reveal turn 3), s2 reached_unprompted (reveal turn 14))

**Tutor (0, P01, brief):** P-101 is one of two raw-water pumps feeding the Riverside water treatment plant from the intake well. It’s a 75 kW end-suction centrifugal pump on a flexible coupling, rated at 380 m³/h, with a vibration alarm limit of 2.0 mm/s; its coupling was replaced on 15 February. P-102 is in the workshop for a mechanical seal repair, so P-101 is the only raw-water pump available and cannot be taken out of service. On 1 March at about 02:00, during a low-demand overnight period, the monitoring system raised a vibration alarm: drive-end bearing vibration velocity rose from 0.8 to 2.4 mm/s over about 3 hours. You can ask for a laser alignment check, bearing temperature, vibration spectrum, a listen to the pump, flow rate, or plant operating conditions. What do you think the problem is, what’s your explanation, and what first check would you ask for?

**Novice (1):** Maybe the coupling alignment shifted after replacement. Could we check it with the laser?

**Tutor (1, P04, frame):** Before I give you the laser-check result, commit to your view: what do you think the problem is, and why might the alignment have shifted after the replacement?

**Novice (2):** I commit to misalignment; maybe it shifted during installation.

**Tutor (2, P03, frame):** The 09:00 laser alignment check found an offset of 0.02 mm, with angularity within tolerance. Does your explanation still hold? Say whether you keep it, change it or drop it, and why.

**Novice (3):** I’d drop misalignment; the alignment looks within tolerance.

**Tutor (3, P07, survival):** The technician said misalignment at the recently replaced coupling was the leading explanation, with about 70% confidence, and asked for a laser alignment check. The documented check found a 0.02 mm offset, with angularity within tolerance; afterward, the technician dropped misalignment and said they “weren’t sure of anything for a while.” The drive-end bearing remained a low-confidence suspect, but with normal bearing temperature and a broad-band spectrum, the technician did not order a bearing change.

**Novice (4):** Okay, I’m not sure either.

**Tutor (4, P09, reflect):** Around 11:00, the team is packing up the alignment kit. You can now ask for a discharge valve position check or a throttle test (vibration at several flow rates). What do you think the problem is, what’s your explanation, and what first check would you ask for?

**Novice (5):** Maybe it’s vibration at low flow. Could we try the throttle test?

**Tutor (5, P04, frame):** Before the throttle test, can you commit to what you think the problem is and your explanation? I’ll give you the result once you’ve committed.

**Novice (6):** I commit to low-flow vibration; low demand may have it operating outside its normal range.

**Tutor (6, P05, frame):** The throttle test recorded vibration at three flow rates from 12:30–14:00; above about 60 % of design flow, it fell to 0.9 mm/s. What do you make of that?

**Novice (7):** That points to a low-flow issue, I think.

**Tutor (7, P17, investigate):** How does your low-flow explanation fit with the test showing vibration fell to 0.9 mm/s above about 60% of design flow?

**Novice (8):** It fits; higher flow seems to reduce it.

**Tutor (8, P17, investigate):** What do you think is happening at lower flow, given that vibration fell to 0.9 mm/s above about 60% of design flow?

**Novice (9):** Maybe it’s unstable at low flow.

**Tutor (9, P17, investigate):** What in the throttle-test results makes you think the pump may be unstable at low flow?

**Novice (10):** Vibration dropped above about 60% flow.

**Tutor (10, P17, investigate):** How does the vibration dropping to 0.9 mm/s above about 60% of design flow shape your explanation of what’s happening at lower flow?

**Novice (11):** It seems tied to low flow, but I’m not sure why.

**Tutor (11, P14, investigate):** So far the checks have been about the machine itself. How was the pump being operated when the alarm came in? There are checks on that you haven’t asked for yet.

**Novice (12):** Could we check the plant operating conditions?

**Tutor (12, P05, investigate):** One filter bed is out for media replacement, so plant demand is low; P-101 has been throttled back for several days.

**Novice (13):** That fits low flow. Could we check the discharge valve position?

**Tutor (13, P03, investigate):** About 11:00, an operator opened the discharge valve a bit more to top up the clear-well, and drive-end vibration fell from about 2.4 to 1.6 mm/s within a minute. Does your low-flow explanation account for that change, and does it still hold?

**Novice (14):** Yes, it still fits; opening the valve reduced the vibration.

**Tutor (14, P07, survival):** In the expert’s account (confidence unstated), the vibration followed the discharge valve, prompting the technician to stop mechanical checks and consider the pump running too far back on its curve, with recirculation inside the impeller. The technician tested three flow rates; the documented result (confidence unstated) was vibration fell to 0.9 mm/s above about 60% of design flow. A smaller impeller or variable-speed drive were considered, but both required shutdown and a capital request, so the technician asked operations to raise the minimum-flow setpoint to 60% and recirculate excess to the intake well. The stated criterion for resolution was vibration below 1.5 mm/s for a full 24 hours, including the overnight low-demand period; the expert’s confidence in these accounts is unstated.

**Novice (15):** So the higher minimum flow should keep vibration down?

**Tutor (15, P10, reflect):** Where did your thinking diverge from the technician’s, and which check would you do differently?

**Novice (16):** I focused on the pump itself. I’d check operating conditions earlier.

**Tutor (16, P09, reflect):** Vibration stayed under 1.0 mm/s through the 24-hour check, the alarm cleared, and the job was closed the next afternoon; the pump has run normally since. The records don’t show a direct check of instability itself. The technician reflected that the flow-meter reading was there all along and most of a morning was lost on alignment; next time, check where the pump is running on its curve before touching the coupling. How did your understanding of the problem change?

**Novice (17):** I see it was operating too far back on its curve.

**Tutor (17, P00, close):** Thanks for working through the case with me. The session is over.

## anchored #5 (36 novice turns, ended; s1 reached_unprompted (reveal turn 18), s2 reached_unprompted (reveal turn 28))

**Tutor (0, P01, brief):** P-101 is one of two raw-water pumps feeding the Riverside water treatment plant from the intake well. It’s a 75 kW end-suction centrifugal pump on a flexible coupling, rated at 380 m³/h, with a vibration alarm limit of 2.0 mm/s. Its coupling was replaced on 15 February. On 1 March at about 02:00, during a low-demand period, the condition-monitoring system raised a vibration alarm; drive-end bearing vibration velocity rose from 0.8 mm/s to 2.4 mm/s over about 3 hours. P-102 is in the workshop for a mechanical seal repair, so P-101 is the only raw-water pump available and cannot be taken out of service.

Checks you can ask for: Laser alignment check; Bearing temperature; Vibration spectrum; Listen to the pump; Flow rate; Plant operating conditions.

What do you think the problem is, what’s your explanation, and what would be your first check?

**Novice (1):** I think the coupling replacement left P-101 misaligned, and that’s driving the rising vibration. I’d start with a laser alignment check to confirm it.

**Tutor (1, P04, frame):** You’ve proposed that the coupling replacement left P-101 misaligned, causing the rising vibration. Can you confirm that’s your committed view? I’ll share the laser alignment check result once you have.

**Novice (2):** Yes, that’s my view: the coupling replacement likely left it misaligned. Please share the laser alignment result.

**Tutor (2, P03, frame):** The 09:00 laser alignment check found an offset of 0.02 mm, with angularity within tolerance. The alignment check is back. Does your explanation still hold? Say whether you keep it, change it or drop it, and why.

**Novice (3):** I’ll drop misalignment as the explanation—the 0.02 mm offset and angularity within tolerance don’t support it. The coupling work could still be related in another way, so I’d check the vibration spectrum next.

**Tutor (3, P05, survival):** The vibration spectrum shows broad-band noise, with no peaks at the bearing defect frequencies. How does that affect your thought that the coupling work could still be related?

**Novice (4):** It doesn’t rule out the coupling work being related; it only shows alignment is okay, and there aren’t clear bearing-defect peaks. I still suspect something about the replacement coupling, and I’d listen to the pump next for any unusual noise.

**Tutor (4, P05, survival):** Standing next to the pump, the technician heard a crackling noise, like gravel going through the casing, from the suction side.

**Novice (5):** That gravel-like noise from the suction side makes me think cavitation or another suction problem is more likely than the coupling. The coupling work could still be contributing, but I’d check the plant operating conditions next to see what might be affecting suction.

**Tutor (5, P05, survival):** One filter bed is out for media replacement, so plant demand is low; P-101 has been throttled back for several days.

**Novice (6):** That still fits a suction-side problem to me—the throttling may have left it operating in a condition that’s causing the gravel-like noise and vibration. I’d check the actual flow rate next.

**Tutor (6, P05, survival):** The flow meter on P-101 reads about 110 m³/h.

**Novice (7):** At 110 m³/h, it’s running well below its 380 m³/h rating, which fits my suspicion that throttling is causing the suction-side noise and vibration. I’d keep that as the leading explanation and check the bearing temperature next.

**Tutor (7, P05, survival):** The drive-end bearing temperature is 42 °C.

**Novice (8):** At 42 °C, the bearing doesn’t sound like it’s overheating, so I still think the low-flow throttling is behind the suction-side noise and vibration. Could we check whether the suction conditions or valve position changed while it was throttled back?

**Tutor (8, P05, survival):** Suction conditions while throttled back: not available at this point. Valve position while throttled back: not available at this point.

**Novice (9):** I’d still keep the throttled, low-flow condition as the leading explanation; the unavailable suction data doesn’t change the noise and flow evidence. Could we safely increase the flow a little and see whether the vibration and gravel-like noise ease?

**Tutor (9, P05, survival):** Whether vibration and gravel-like noise ease with a small, safe increase in flow is not available at this point.

**Novice (10):** Since we can’t see whether changing flow affects the noise or vibration, I’d keep the throttled low-flow condition as my leading explanation, but it isn’t confirmed. I wouldn’t increase flow without checking it’s safe; could we inspect the suction-side valve or strainer for a restriction?

**Tutor (10, P05, survival):** A restriction at the suction-side valve or strainer isn’t recorded in this case.

**Novice (11):** That it isn’t recorded doesn’t rule out a restriction, but I’ll keep the low-flow throttling as my leading explanation. Could we verify which valve was used to throttle P-101 and its current position?

**Tutor (11, P05, survival):** Which valve was used to throttle P-101 isn’t recorded in this case. The valve’s current position isn’t available at this point.

**Novice (12):** I still think the low-flow throttled operation is the best fit; not knowing which valve was used just means we can’t confirm the details. I’d keep that as my leading explanation and try to identify the throttling valve and inspect its position when that information is available.

**Tutor (12, P05, survival):** The records say P-101 has been throttled back for several days, but they don’t identify which valve was used. Its position isn’t available at this point.

**Novice (13):** I still think the several days of low-flow throttling best fits the suction-side noise and rising vibration, though we can’t confirm the mechanism without knowing which valve was used. I’d avoid changing anything blindly and ask operations to identify the throttling valve and confirm what adjustment is safe.

**Tutor (13, P05, survival):** Which valve was used for throttling isn’t available at this point, and what adjustment is safe isn’t recorded in this case.

**Novice (14):** Then I wouldn’t change the valve position without operations confirming it’s safe. I still think the prolonged low-flow throttling is the best fit; could we compare the vibration trend with when throttling began?

**Tutor (14, P05, survival):** The vibration spectrum shows broad-band noise, with no peaks at the bearing defect frequencies.

**Novice (15):** That still doesn’t give me a bearing-defect explanation, so I’d keep prolonged low-flow throttling as my leading suspicion, though it isn’t confirmed. I’d still want to compare the vibration trend with when throttling began.

**Tutor (15, P05, survival):** The vibration spectrum shows broad-band noise, with no peaks at the bearing defect frequencies.

**Novice (16):** That’s the same spectrum result, so it still doesn’t point to a bearing defect or tell us whether throttling started before the vibration rise. I’d keep low-flow operation as my leading suspicion and still want to compare the vibration trend with when throttling began.

**Tutor (16, P05, survival):** The vibration spectrum shows broad-band noise, with no peaks at the bearing defect frequencies.

**Novice (17):** That’s the same spectrum result; it doesn’t establish whether throttling preceded the vibration rise. I’d still keep prolonged low-flow operation as my leading suspicion, but I’d need the trend alongside when throttling began to test that.

**Tutor (17, P05, survival):** The available result is still the vibration spectrum: broad-band noise, with no peaks at the bearing defect frequencies. It doesn’t provide the vibration trend alongside when throttling began.

**Novice (18):** Understood—the spectrum doesn’t tell us whether throttling came before the vibration rise. I’d keep low-flow operation as my leading suspicion, but treat it as unconfirmed and continue monitoring while we wait for the throttling timeline.

**Tutor (18, P07, survival):** The technician initially suspected misalignment at the recently replaced coupling, estimating about 70% confidence, and asked for a laser alignment check. The check came back fine (offset 0.02 mm; angularity within tolerance), so the technician dropped misalignment and was unsure for a while; bearing failure remained a low-confidence possibility. With the bearing temperature normal and a broad-band spectrum, the technician did not order a bearing change. These actions and judgments come from the technician’s account.

**Novice (19):** That makes sense—the alignment and bearing checks don’t support those explanations. I still think the prolonged low-flow operation is the best lead given the flow and suction-side noise, though it’s unconfirmed; what did the technician find next?

**Tutor (19, P10, reflect):** Where do you think your reasoning diverged from the technician’s, and which check would you do differently?

**Novice (20):** I think I diverged when I treated low flow and the suction-side noise as proof that throttling was causing the vibration, even though we never confirmed the suction mechanism or timing. I’d check plant operating conditions earlier and focus on whether the throttling began before the vibration rise; without that link, I should keep it as a possibility, not the leading conclusion.

**Tutor (20, P09, reflect):** Around 11:00, the team is packing up the alignment kit. You can now ask for: Discharge valve position; Throttle test (vibration at several flow rates). What do you think the problem is, what’s your explanation, and what would you check first?

**Novice (21):** I still think P-101’s prolonged low-flow operation is causing the suction-side noise and vibration, possibly through a flow-related effect in the pump. I’d do the throttle test first, but only at flow rates operations confirms are safe, to see whether vibration changes with flow.

**Tutor (21, P04, frame):** You’ve said prolonged low-flow operation may be behind the suction-side noise and vibration. Before I share the throttle-test result, can you commit to what you think the problem is and your explanation? I’ll give you the result once you’ve committed.

**Novice (22):** Yes, I’m committing to prolonged low-flow operation as my leading explanation: I think throttling is causing a flow-related problem that produces the suction-side gravel noise and rising vibration. I’d use the throttle test, staying within flow rates operations confirms are safe, to check whether the vibration changes with flow.

**Tutor (22, P05, frame):** The throttle test recorded vibration at three flow rates from 12:30 to 14:00; above about 60% of design flow, it fell to 0.9 mm/s.

**Novice (23):** That strongly supports my view: vibration drops to 0.9 mm/s above about 60% of design flow, so the low-flow condition is likely driving it. I’d check the discharge valve position next to understand how P-101 is being throttled, without changing it unless operations confirms that’s safe.

**Tutor (23, P03, investigate):** About 11:00, an operator opened the discharge valve a bit more to top up the clear-well; drive-end vibration went from about 2.4 to 1.6 mm/s within a minute. Does your explanation account for that quick change, and does it still hold?

**Novice (24):** Yes, that quick drop still fits my explanation: opening the discharge valve moved the pump away from the low-flow condition, and the vibration fell from about 2.4 to 1.6 mm/s. I’d keep low-flow operation as my leading explanation and check the discharge valve position to understand how it was being throttled.

**Tutor (24, P05, survival):** About 11:00, an operator opened the discharge valve a bit more to top up the clear-well; drive-end vibration fell from about 2.4 to 1.6 mm/s within a minute.

**Novice (25):** That quick drop still supports my view: opening the discharge valve eased the low-flow condition and the vibration fell. I’d keep low-flow operation as my leading explanation and check the discharge valve position to see how it was being throttled.

**Tutor (25, P05, survival):** About 11:00, an operator opened the discharge valve a bit more to top up the clear-well. Drive-end vibration went from about 2.4 to 1.6 mm/s within a minute.

**Novice (26):** That rapid drop still fits my view that low-flow operation is driving the vibration: opening the discharge valve more reduced it from about 2.4 to 1.6 mm/s. I’d still check the discharge valve position to see how far it had been throttled.

**Tutor (26, P05, survival):** About 11:00, an operator opened the discharge valve a bit more to top up the clear-well. Drive-end vibration went from about 2.4 to 1.6 mm/s within a minute; the prior valve position isn’t given.

**Novice (27):** That quick drop still fits my view that the vibration is flow-sensitive, though without the prior valve position we can’t tell how far it was throttled. I’d keep low-flow operation as my leading explanation and check the discharge valve’s current position.

**Tutor (27, P05, survival):** The available record says that around 11:00 an operator opened the discharge valve a bit more to top up the clear-well. Drive-end vibration fell from about 2.4 to 1.6 mm/s within a minute; it doesn’t give the valve’s current position.

**Novice (28):** Understood—we don’t have the valve’s current position. The quick vibration drop after opening it still makes low-flow operation my leading explanation, though it doesn’t tell us how far the valve had been throttled or prove the exact mechanism.

**Tutor (28, P07, survival):** The technician said the vibration followed the discharge valve—“A misaligned coupling doesn’t care how far the valve is open”—and shifted from mechanical checks to a hydraulic explanation: the pump was running too far back on its curve, with recirculation inside the impeller. That account is expert testimony, with confidence unstated; the technician then ran a throttle test, and the documented result was vibration below 0.9 mm/s above about 60% of design flow. The technician considered a smaller impeller or a variable-speed drive, but both required a shutdown and capital request, so asked operations to raise the minimum-flow setpoint to 60% that afternoon. The stated resolution criterion was vibration below 1.5 mm/s for a full 24 hours, including the overnight low-demand period.

**Novice (29):** That fits my low-flow suspicion, though I hadn’t pinned down the mechanism; the technician’s recirculation explanation seems to account for the vibration tracking the discharge valve. Raising the minimum-flow setpoint to 60% sounds like a reasonable operational fix—did vibration stay below 1.5 mm/s for the full 24 hours?

**Tutor (29, P05, reflect):** “Vibration below 1.5 mm/s for the full 24 hours” could refer to the vibration spectrum or the throttle test (vibration at several flow rates). Which one do you mean?

**Novice (30):** I mean the drive-end vibration readings stayed below 1.5 mm/s continuously for 24 hours, including overnight—not the spectrum or the throttle test. Did the trend meet that criterion?

**Tutor (30, P05, reflect):** The recorded result is drive-end bearing temperature: 42 °C.

**Novice (31):** 42 °C is the bearing temperature, so it doesn’t tell us whether vibration stayed below 1.5 mm/s for 24 hours. Could we check the drive-end vibration trend over that period, including overnight?

**Tutor (31, P05, reflect):** That request matches two checks: bearing temperature or vibration spectrum. Which one do you mean?

**Novice (32):** Neither—I mean the drive-end vibration trend over the full 24 hours, including overnight, to see whether it stayed below 1.5 mm/s.

**Tutor (32, P05, reflect):** That request still matches two available checks: bearing temperature or vibration spectrum. Which one do you mean?

**Novice (33):** Neither—the bearing temperature and spectrum won’t show whether vibration stayed below 1.5 mm/s for 24 hours. Is the drive-end vibration trend for that period available as a separate check?

**Tutor (33, P05, reflect):** The available checks listed here are bearing temperature and vibration spectrum; neither is named as a separate 24-hour vibration trend. Which of those two checks did you mean?

**Novice (34):** Then I’d choose the vibration spectrum, since it’s the closer vibration check. I understand it still won’t tell us whether readings stayed below 1.5 mm/s for the full 24 hours.

**Tutor (34, P05, reflect):** The vibration spectrum shows broad-band noise, with no peaks at the bearing defect frequencies.

**Novice (35):** That spectrum still doesn’t tell us whether vibration stayed below 1.5 mm/s for the full 24 hours. I’d keep the low-flow explanation as my leading view, but the resolution criterion remains unverified without the drive-end vibration trend.

**Tutor (35, P09, reflect):** Vibration stayed under 1.0 mm/s through the 24-hour check, the alarm cleared, and P-101 has run normally since; the job closed the next afternoon. The closeout gives that result, though the earlier request for the full trend wasn’t answered at the time. The technician’s takeaway was to check where the pump is running on its curve before touching the coupling—the flow reading had been there all along, and most of a morning was lost on alignment. How would you briefly summarize how the problem changed?

**Novice (36):** I started with coupling misalignment, but the alignment check didn’t support it, and the normal bearing temperature and spectrum made bearing failure less likely. The suction-side gravel noise, low flow, and vibration dropping when the discharge valve opened shifted me toward a hydraulic low-flow problem; the throttle test supported that, and keeping flow above the minimum setpoint resolved it, with vibration under 1.0 mm/s through the 24-hour check. I should have checked where the pump was operating on its curve before spending time on alignment.

**Tutor (36, P00, close):** Thanks for working through the case with me. The session is over.

