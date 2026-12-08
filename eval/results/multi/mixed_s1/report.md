# Lean and energy improvement report: Demo Factory (fictional), week starting 2026-11-23

## 1. Summary
This week's approved actions focus on resolving material-related availability losses and optimizing energy consumption through load shifting and demand-based control. The approved improvements result in a total weekly saving of 82.57 EUR and 38.53 EUR (cost avoidance), alongside a recovery of 421.2 min of production time and a reduction of 351.5 kWh. The total estimated yearly savings from these actions amount to 6297.2 EUR, 18278.0 kWh, and 21902.4 min of recovered stop time.

## 2. Main losses found
| Issue | Machine | Impact |
| :--- | :--- | :--- |
| Frequent unknown stops | PRESS-1 | 421.2 min (weekly UNKNOWN stops) |
| Load shifting potential for curing oven batches | OVEN-1 | 82.57 EUR (weekly saving) |
| Excess load on air compressor during off-hours | COMP-1 | 351.5 kWh / 38.53 EUR (weekly excess) |

## 3. Root causes
* **PRESS-1:** Recurring jams caused by Supplier B material (batch B-17) sticking to the die, which operators clear manually without logging specific stop codes.
* **OVEN-1:** Batch scheduling is rigidly tied to the morning meeting/shift handover, causing the curing cycle to land entirely in premium-tariff hours.
* **COMP-1:** Absence of demand-based control/scheduling (machine runs 24/7) combined with a system air leak at the press line.

## 4. Approved actions
| Action | Owner | Effort | Savings per year | KPI |
| :--- | :--- | :--- | :--- | :--- |
| Two-part kaizen: Supplier non-conformance/die adjustment and implementation of MATERIAL-JAM MES code | Production supervisor | medium | 21902.4 min | Weekly UNKNOWN stop minutes and share of MATERIAL-JAM logs |
| Two-part fix: Install demand-based control/scheduling and repair air-hose leak at press line | Maintenance | low | 2003.56 EUR / 18278.0 kWh | COMP-1 off-hours energy consumption and compressor cycling frequency |
| Introduce tariff-aware batch scheduling and batch logging for off-peak loading | Production supervisor | medium | 4293.64 EUR | OVEN-1 start time vs tariff and weekly energy cost |

## 5. Actions not approved
None.

## 6. How to follow up
Next week, we will monitor the following KPIs:
* Weekly UNKNOWN stop minutes on PRESS-1 (target: <10 min/week).
* Share of stops logged with the new MATERIAL-JAM code.
* COMP-1 energy consumption during off-hours (target: ~0 kWh/week).
* COMP-1 compressor cycling frequency when the hall is idle.
* OVEN-1 start time relative to electricity tariffs (share of batches in off-peak hours).
* Weekly OVEN-1 energy cost in EUR.

## 7. Method and limits
This report is based on one week of data. Figures are estimates for internal use. Electricity prices used are real Finnish electricity prices. CO2 data was not available.