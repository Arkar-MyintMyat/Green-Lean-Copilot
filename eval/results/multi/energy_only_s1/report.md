# Lean and energy improvement report: Demo Factory (fictional), week starting 2026-11-23

## 1. Summary
This report identifies several energy waste and quality loss opportunities. The approved actions will result in a total weekly saving of 121.45 EUR and a total yearly saving of 7241.52 EUR. These improvements focus on optimizing batch scheduling, implementing shutdown procedures, and standardizing changeover processes.

## 2. Main losses found
| issue | machine | impact |
| :--- | :--- | :--- |
| Avoidable energy cost: Batch process timing | OVEN-1 | 82.19 EUR weekly saving potential |
| Continuous operation of air compressor during off-hours | COMP-1 | 38.62 EUR excess cost per week |
| High scrap rate on CNC-2 | CNC-2 | 1.74% weekly scrap rate |
| Excess idle power on CNC-2 during off-hours | CNC-2 | 17.37 EUR excess cost per week |

## 3. Root causes
- OVEN-1 batches are started by a fixed daily routine rather than being deliberately scheduled against the time-of-day electricity tariff.
- COMP-1 is a shared plant-air utility with no assigned owner, no documented end-of-shift shutdown procedure, and no automatic off-hours scheduling/interlock.
- Changeover/setup on CNC-2 is performed without a controlled fixture-kit verification and first-article check.
- CNC-2 has no enforced end-of-shift or automatic power-down that moves the machine from IDLE to the low-power OFF state during off-hours.

## 4. Approved actions
| action | owner | effort | savings per year | KPI |
| :--- | :--- | :--- | :--- | :--- |
| Introduce energy-aware batch scheduling for OVEN-1 | production supervisor | low | 4330.04 EUR | OVEN-1 batch energy cost per day (EUR) and actual batch start hour vs target window |
| Assign owner for COMP-1, add shutdown step, and repair leaking air-hose | maintenance | low | 2008.24 EUR | COMP-1 state (RUN vs OFF) during off-hours and off-hours kWh drawn per week |
| Introduce SMED-style standardised changeover with fixture-kit verification and first-article sign-off | production supervisor | medium | N/A (Scrap reduction) | CNC-2 daily/weekly scrap rate (%) trended toward 0.83% |
| Establish mandatory end-of-shift power-down step or automatic timer for CNC-2 | production supervisor | low | 903.24 EUR | CNC-2 end-of-shift state (IDLE vs OFF) and off-hours kWh drawn per week |

## 5. Actions not approved
None.

## 6. How to follow up
Next week, we will monitor the following KPIs:
- OVEN-1 batch energy cost per day and start hour compliance.
- COMP-1 off-hours state and weekly kWh consumption.
- CNC-2 daily/weekly scrap rate trends.
- CNC-2 end-of-shift state (IDLE vs OFF) and off-hours kWh consumption.

## 7. Method and limits
This report is based on one week of data using real Finnish electricity prices. Figures are estimates for internal use.