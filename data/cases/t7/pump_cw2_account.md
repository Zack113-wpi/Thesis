# CW-2 night vibration, September 2026: the account (T7 fixture, invented)

This account is invented for T7. It was not captured from an expert. It is the input of the fixture case `pump-cw2-offcurve` (`pump_cw2_offcurve.yaml`). T7's sequencer uses it as a remedial case for the second turning point of the P-101 reference case.

CW-2 is one of two chilled-water pumps serving Harbour House, a nine-storey office building. It is a 30 kW fixed-speed end-suction centrifugal pump, rated at 150 m³/h. The air-handling units' control valves throttle the chilled-water flow to match the building's demand. The vibration alarm limit is 2.8 mm/s.

In late August a contractor made energy-saving changes to the chilled-water controls. From the first week of September, CW-2 raised vibration alarms most nights between about 00:30 and 05:00, and they cleared by the morning. The night security guard reported a rumbling noise from the plant room.

CW-2 was twelve years old and had never had its bearings changed, so I thought the bearings were worn.

During a night alarm I checked the bearing temperatures: 38 °C at both ends, normal for this pump. Then I pulled two weeks of trends from the building management system, for the vibration and for the building's chilled-water demand. The vibration rose each evening as the demand fell and dropped each morning as it rose. It was high whenever the demand was under about 30 % of design. Worn bearings don't care how many offices are empty.

That turned it around for me. It wasn't the bearings: at night, with most of the control valves shut, the pump was running too far back on its curve. I went looking for what had changed, and found that the contractor's energy-saving work had closed the chilled-water bypass valve that used to keep a minimum flow through the pumps.

I had the bypass valve reopened partway, to keep about 30 % of design flow through the pump at night. A variable-speed drive, so the pump slows down at low demand, would be the better long-term fix.

The night alarms stopped, and the vibration has stayed under 1.5 mm/s at night since.

When vibration comes and goes with the load, look at where the pump runs on its curve before you look at the bearings.
