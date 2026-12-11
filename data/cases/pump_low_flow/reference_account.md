# P-101 vibration, March 2026: the full account (reference)

This is the whole P-101 story in one document: the first-pass account (`first_pass.md`) with everything the hidden full story (`full_story.yaml`) adds, written as the technician would tell it. It is the input of the T1 fixture case `pump-p101-ref` (`reference_case.yaml`), the reference capture that the mock lesson is built on. It adds no facts beyond those two files.

P-101 is one of the two raw-water pumps that feed the Riverside water treatment plant from the intake well. It is a 75 kW end-suction centrifugal pump on a flexible coupling, rated at 380 m³/h. The coupling was replaced on 15 February. The vibration alarm limit is 2.0 mm/s.

At the time, one filter bed was out for media replacement, so plant demand was low and P-101 had been throttled back for days. The standby pump, P-102, was in the workshop for a mechanical seal repair, so P-101 was the only raw-water pump we had and couldn't be taken out of service. Anything that needed a shutdown was out.

On 1 March at about 02:00, during the overnight low-demand period, the condition-monitoring system raised a vibration alarm on P-101. Velocity at the drive-end bearing had risen from 0.8 mm/s to 2.4 mm/s over about three hours.

I came in at 07:00. Because the coupling had been replaced only two weeks before, I was fairly sure it was shaft misalignment, maybe 70 percent, and I asked for a laser alignment check. I also considered that the drive-end bearing was going. Before the alignment check I stood next to the pump for a few minutes. It didn't sound like a misaligned pump: there was a crackling noise, like gravel going through the casing, and it came from the suction side. I noted it, but I still thought the coupling was the most likely problem because it had just been replaced.

We did the alignment check at 09:00. The offset was 0.02 mm and the angularity was within tolerance, so alignment was fine. After that I wasn't sure of anything for a while. I didn't order a bearing change: the bearing temperature was normal at 42 °C and the spectrum was broad-band noise, not the bearing defect frequencies.

Around 11:00, while we were packing up the alignment kit, an operator opened the discharge valve a bit more to top up the clear-well. I was still watching the vibration readout, and it dropped from about 2.4 to 1.6 mm/s within a minute. A misaligned coupling doesn't care how far the valve is open. That was the point where I stopped treating it as a mechanical fault. Up to then I had been working through alignment and the bearings. After that I saw it as the pump running too far back on its curve, with recirculation inside the impeller.

So instead of more mechanical checks I looked at the flow meter: P-101 was only putting out about 110 m³/h, under a third of its rating. I set up a throttle test, to see whether the vibration followed the flow. It ran from about 12:30 to 14:00, at three different flow rates. Above about 60 % of design flow the vibration fell to 0.9 mm/s.

The proper fix would have been a smaller impeller or a variable-speed drive, so the pump suits the low flow. Both meant shutting the pump down and a capital request. Raising the minimum-flow setpoint and recirculating to the intake well could be done that afternoon from the control room, so at 15:00 I asked operations to raise P-101's minimum-flow setpoint to 60 % of design flow, recirculating the excess back to the intake well.

I wanted the vibration below 1.5 mm/s for a full 24 hours, including the overnight low-demand period, because that is when it had alarmed. It stayed under 1.0, the alarm cleared, and I closed the job the next afternoon. The pump has run normally since.

Next time I see vibration on a pump, I will check where it is running on its curve before I touch the coupling. The flow meter reading was there all along. I lost most of a morning on alignment.
