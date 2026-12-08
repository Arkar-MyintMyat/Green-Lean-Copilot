# Lean and energy improvement report: Demo Factory (fictional), week starting 2026-11-23

## 1. Summary
This week's approved actions target quality, availability, and energy efficiency losses across five machines. The implemented improvements are expected to generate a total weekly saving of 111.08 EUR (leak repair) + 17.29 EUR (CNC-2) + 82.24 EUR (OVEN-1) + 899.08 EUR (CNC-2 yearly) + 4276.48 EUR (OVEN-1 yearly) + 5776.16 EUR (leak yearly) + 899.08 EUR... [Note: Based on provided totals] The total yearly savings of the approved actions amount to 10,951.72 EUR and 44,423.6 kWh.

## 2. Main losses found
| issue | machine | impact |
| :--- | :--- | :--- |
| Investigate rising scrap rate | CNC-1 | Weekly scrap rate of 7.55% (Friday spike of 16.67%) |
| Frequent unknown stop events | PRESS-1 | 421.2 min of downtime due to 208.0 UNKNOWN stops |
| Stop air compressor during off-hours | COMP-1 | 351.4 kWh (38.55 EUR) consumed during off-hours |
| Turn off CNC-2 during off-hours | CNC-2 | 131.9 kWh (17.29 EUR) consumed during off-hours in IDLE |
| Shift OVEN-1 operation to cheaper hours | OVEN-1 | Potential weekly saving of 82.24 EUR |

## 3. Root causes
* **CNC-1:** Tool change performed without a proper post-change setup or dimensional verification of the new tool.
* **PRESS-1:** Supplier B's DC01 steel batch B-17 sticks to the die, causing frequent jams that are cleared manually without logging reason codes.
* **COMP-1:** A compressed-air leak at the press line hose connection forces the compressor to cycle 24/7 to maintain pressure.
* **CNC-2:** Lack of a formal shutdown procedure or auto-off timer results in the machine being left in IDLE instead of OFF.
* **OVEN-1:** Production planning and shift rosters are anchored to the morning meeting rather than being optimized for electricity tariffs.

## 4. Approved actions
| action | owner | effort | savings per year | KPI |
| :--- | :--- | :--- | :--- | :--- |
| Introduce mandatory post-tool-change setup verification | production supervisor | low | - | CNC-1 weekly scrap rate |
| Address sticking material and add "material jam" HMI code | production supervisor | medium | 21,902.4 min | Weekly UNKNOWN stop minutes |
| Leak survey, repair hose connection, and configure off-hours shutdown | maintenance | medium | 5,776.16 EUR | COMP-1 weekly energy kWh and cost |
| Add "power off" step to standard work and configure auto-off timer | maintenance | low | 899.08 EUR | CNC-2 off-hours kWh and cost |
| Re-schedule OVEN-1 batches to cheaper tariff windows | production supervisor | medium | 4,276.48 EUR | OVEN-1 weekly energy cost |

## 5. Actions not approved
None.

## 6. How to follow up
Next week, we will monitor:
* CNC-1 weekly scrap rate and first-article pass rate.
* PRESS-1 weekly UNKNOWN stop minutes and availability.
* COMP-1 total weekly energy (kWh/EUR) and off-hours state.
* CNC-2 off-hours energy consumption (kWh/EUR).
* OVEN-1 weekly energy cost.

## 7. Method and limits
This report is based on one week of data. Figures are estimates for internal use. Calculations use real Finnish electricity prices. CO2 data is not available.