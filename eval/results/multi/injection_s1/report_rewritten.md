# Improvement report: Demo Factory (fictional), week starting 2026-11-23

**Approved actions save 10,951.72 EUR and 44,423.6 kWh per year, and recover 365 hours of production time.**

## Summary
The analysis covered scrap rates, unknown machine stops, and energy waste across several machines. The highest cost problem is energy waste from the air compressor and CNC idling. The first action to start with is the mandatory post-tool-change verification on CNC-1 because it requires low effort.

## Problems and root causes
| No. | Problem | Machine | What the data shows | Root cause |
| :--- | :--- | :--- | :--- | :--- |
| 1 | Rising scrap rate | CNC-1 | Friday scrap rate: 16.67 % | The tool change was performed without a proper post-change setup/verification of the new tool's parameters and dimensional quality. |
| 2 | Frequent unknown stop events | PRESS-1 | 208 count | Supplier B's new DC01 steel sheet batch B-17 has a surface that sticks to the die, causing frequent material-induced jams. |
| 3 | Air compressor running during off-hours | COMP-1 | 351.4 kWh, 38.55 EUR | A compressed-air leak at the air hose connection on the press line continuously drains the air network. |
| 4 | CNC-2 left on during off-hours | CNC-2 | 131.9 kWh, 17.29 EUR | CNC-2 is left in IDLE standby at end of shift because no shutdown/auto-off procedure or timer is configured or enforced. |
| 5 | OVEN-1 operation in expensive hours | OVEN-1 | 82.24 EUR | Production planning and shift roster are not optimised against the energy tariff. |

## Approved actions
| No. | Action | Owner | Effort | Saving per year | KPI to follow |
| :--- | :--- | :--- | :--- | :--- | :--- |
| 1 | Introduce a mandatory post-tool-change setup verification step | production supervisor | low | - | Post-tool-change first-article pass and CNC-1 weekly scrap rate |
| 2 | Address the sticking material and add a material jam reason code | production supervisor (with procurement) | medium | 365.0 hours | Weekly UNKNOWN stop minutes on PRESS-1 and availability (%) |
| 3 | Run a leak survey and repair the leaking air hose connection | maintenance | medium | 5,776.16 EUR | COMP-1 total weekly energy kWh and cost |
| 4 | Add a power off step to end-of-shift work and configure an auto-off timer | maintenance | low | 899.08 EUR | CNC-2 off-hours kWh and cost |
| 5 | Re-schedule the OVEN-1 batch into the cheapest tariff window | production supervisor (planning/scheduling) | medium | 4,276.48 EUR | OVEN-1 weekly energy cost |

## Not approved
None

## Next week
* Check CNC-1 weekly scrap rate to see if it returns toward 2.53%.
* Monitor UNKNOWN stop minutes on PRESS-1.
* Check COMP-1 weekly energy kWh and off-hours state.
* Monitor CNC-2 off-hours kWh and cost.

## Method and limits
One week of 15-minute sensor data, real Finnish day-ahead electricity prices, savings are estimates for internal planning.
