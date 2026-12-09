# Incident report: slow pressure build-up on Press 4

Author: maintenance lead, stamping line B
Date of report: 2026-03-16

## Summary
Press 4 (400-ton hydraulic press, single variable-displacement piston pump) started missing its cycle time on the night shift of 14 March. The fault was traced to internal wear in the main pump. The pump was replaced on 15 March and the press returned to normal.

## What happened
On 14 March at about 22:00 the line supervisor called us because Press 4 was holding up the line. Cycle time had gone from the usual 12 s to 19 s. The pressure gauge on the main manifold peaked at 182 bar against the 210 bar setpoint, and it climbed slowly instead of snapping up as it normally does.

The line had to keep running until the weekend changeover, so we could not take the press down for more than two hours at a time.

My first thought was the main relief valve. On this press the relief valve has stuck partly open twice before, and a leaking relief valve gives exactly this picture: the pump runs fine but pressure never reaches setpoint. We isolated the valve and bench-tested it at 23:30. It cracked at 212 bar and sealed cleanly, so the relief valve was not the problem.

While the valve was out I looked at the tank. Oil temperature was 68 °C. On this press it normally sits between 45 and 50 °C. Return filter differential pressure was 0.8 bar, which is normal, so the filter was not restricting flow.

On 15 March at 06:00 we measured the pump case drain flow with a flow meter: 9 L/min. The manufacturer's limit for this pump is 4 L/min. High case drain together with hot oil told me the pump was leaking internally. We replaced the pump that afternoon.

## Result
After the pump change, the manifold reached 211 bar in under a second and cycle time was back to 12 s. Oil temperature settled at 47 °C within two hours. Teardown of the old pump showed scoring on the valve plate.

## Open points
We still do not know why the valve plate scored after only 9,000 hours. An oil sample has been sent for particle counting.
