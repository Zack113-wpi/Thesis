# Incident report: weak clamp on Molding Machine 7

Author: shift technician, molding hall
Date of report: 2026-05-22

## Summary
Molding Machine 7 (a 250-ton hydraulic injection-molding machine) started producing parts with flash on 20 May because the clamp was not holding full tonnage. The cause was a drifting clamp-pressure transducer that read high, so the controller backed off pressure too early. The transducer was replaced on 21 May.

## Sequence of events
On 20 May at 06:10 the quality inspector rejected a tray of housings for flash along the parting line. The HMI showed clamp pressure at 210 bar, which is the setpoint. Cycle time was normal at 31 s.

My first thought was that the pump was worn, because the pump on Machine 5 had failed the month before with similar symptoms. I planned to measure case drain flow.

Before setting up the flow meter, I fitted a mechanical test gauge at the clamp manifold to get a second reading. The gauge showed 182 bar while the HMI still said 210 bar. Oil temperature was normal at 48 °C.

That told me the hydraulics were doing what the controller asked; the controller was being told the wrong pressure. I stopped the pump checks and looked at the clamp-pressure transducer. Its output at zero pressure was 0.6 V instead of 0.5 V.

On 21 May we replaced the transducer. The HMI and the test gauge then agreed within 2 bar and flash stopped.

## Notes
Next time I will check the reading against a mechanical gauge before suspecting hydraulic components. We could not stop the machine for more than one hour during the day shift.
