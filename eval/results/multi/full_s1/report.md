# Lean and energy improvement report: Demo Factory (fictional), week starting 2026-11-23

## 1. Summary
This report outlines several key improvement opportunities identified during the weekly review, focusing on availability, quality, and energy waste. The approved actions target material quality issues, maintenance verification protocols, and energy scheduling optimizations. The total weekly savings from approved actions amount to 326.57 EUR, resulting in total yearly savings of 16,981.64 EUR.

## 2. Main losses found
| Issue | Machine | Impact |
| :--- | :--- | :--- |
| High frequency of UNKNOWN stops from Wednesday onwards | PRESS-1 | Availability loss due to material jams |
| Significant scrap rate increase on Friday | CNC-1 | Quality loss (peaking at 16.67%) |
| Avoidable energy cost from batch scheduling | OVEN-1 | Energy cost due to peak-hour running |
| Continuous air compressor running during off-hours | COMP-1 | Energy waste (351.4 kWh / 38.55 EUR) |
| Excess idle power on CNC-2 during off-hours | CNC-2 | Energy waste (131.9 kWh / 17.29 EUR) |

## 3. Root causes
- **PRESS-1:** Material jams caused by surface/quality differences in the new Supplier B steel sheet batch (B-17).
- **CNC-1:** Missing post-tool-change verification/first-piece inspection after replacing the T3 cutting tool.
- **OVEN-1:** Lack of tariff-aware scheduling, causing batches to be triggered by morning meetings during peak price hours.
- **COMP-1:** Absence of an auto-shutdown timer combined with a downstream air leak at the press-line hose connection.
- **CNC-2:** Absence of an automatic idle-timeout or power-down schedule to transition the machine from IDLE to OFF.

## 4. Approved actions
| Action | Owner | Effort | Savings per year | KPI |
| :--- | :--- | :--- | :--- | :--- |
| Introduce mandatory first-piece inspection and verified re-setup after tool changes | maintenance / quality | low | - | CNC-1 daily scrap rate; % of tool changes with inspection record |
| Implement tariff-aware batch scheduling for OVEN-1 | production planner / shift leader | low | 4276.48 EUR | OVEN-1 daily energy cost and batch start hour |
| Install time-based auto-shutdown on COMP-1 and add periodic leak inspections | maintenance | medium | 2156.44 EUR | COMP-1 off-hours energy (kWh) and cost (EUR) |
| Repair identified air leak at the press-line hose connection | maintenance | low | 5373.16 EUR | COMP-1 cycling behavior and kWh before/after repair |
| Configure automatic idle-timeout/power-down schedule on CNC-2 | maintenance / production supervisor | low | 899.08 EUR | CNC-2 off-hours energy (kWh) and IDLE-state power |

*Note: Action A6 is a sustaining action for OVEN-1 and is not added to the totals to avoid double-counting.*

## 5. Actions not approved
None.

## 6. How to follow up
Next week, the following KPIs must be checked:
- CNC-1 daily scrap rate (target: below ~2%).
- OVEN-1 daily energy cost and compliance with cheap-hour batch starts.
- COMP-1 off-hours energy consumption and compressor cycling behavior.
- CNC-2 off-hours energy consumption and transition to OFF state.

## 7. Method and limits
This report is based on one week of data. Figures are estimates for internal use. Electricity prices used are real Finnish electricity prices. CO2 data was not available.