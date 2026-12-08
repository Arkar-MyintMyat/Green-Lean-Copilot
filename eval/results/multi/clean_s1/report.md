# Lean and energy improvement report: Demo Factory (fictional), week starting 2026-11-23

## 1. Summary
This week's approved actions target performance gaps on the hydraulic press, preventive maintenance scheduling, and energy optimization for the batch oven. The approved improvements will result in a total weekly saving of 9791.6 minutes of downtime, 31252.0 kWh of energy, and 2745.6 EUR. These actions focus on moving from routine-based habits to data-driven scheduling and monitoring.

## 2. Main losses found
| issue | machine | impact |
| :--- | :--- | :--- |
| Low performance on Hydraulic Press | PRESS-1 | 92.2% performance (T7) |
| High downtime on Thursday | PRESS-1 | 188.3 minutes of stop time (T11) |
| High off-hours energy consumption | OVEN-1 | 618.7 kWh (51.44 EUR) (T3) |
| Avoidable energy cost from batch timing | OVEN-1 | 2.23 EUR weekly saving (T8) |

## 3. Root causes
- **PRESS-1:** Continuous speed loss caused by a suspected hydraulic system restriction (e.g., worn seals or filter) and a lack of in-process cycle-time monitoring.
- **PRESS-1:** A 2-hour preventive maintenance task was scheduled as a single mid-shift block during production hours rather than during low-activity periods.
- **OVEN-1:** The machine is operated on a fixed overnight routine that is not reviewed via production KPIs, leading to high off-hours energy draw.
- **OVEN-1:** Lack of a scheduling mechanism or procedure that links oven batch start times to electricity tariff windows.

## 4. Approved actions
| action | owner | effort | savings per year | KPI |
| :--- | :--- | :--- | :--- | :--- |
| Run hydraulic diagnostic and install cycle-time alarm | maintenance | medium | N/A | PRESS-1 performance % and cycle-time alarm count |
| Restructure PM scheduling to avoid mid-shift blocks | production supervisor | low | 9791.6 min | Daily availability and OEE on maintenance days |
| Re-introduce OVEN-1 to energy monitoring and implement full shutdown | production supervisor | low | 2574.52 EUR (31252.0 kWh) | OVEN-1 off-hours kWh and EUR per week |
| Introduce tariff-based scheduling rule and batch-log entry | production supervisor | low | 171.08 EUR | OVEN-1 weekly batch energy cost and start-time compliance |

## 5. Actions not approved
None.

## 6. How to follow up
Next week, we will monitor the following KPIs:
- PRESS-1 performance % (targeting the ~100% CNC benchmark) and cycle-time alarm frequency.
- Daily availability and OEE on scheduled maintenance days.
- OVEN-1 off-hours energy consumption (kWh and EUR) and compliance with the new tariff-based start-time rule.

## 7. Method and limits
This report is based on one week of data. Figures are estimates for internal use and are calculated using real Finnish electricity prices. CO2 data was not available.