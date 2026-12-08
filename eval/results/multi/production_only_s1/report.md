# Lean and energy improvement report: Demo Factory (fictional), week starting 2026-11-23

## 1. Summary
This week's investigation identified significant quality losses on CNC-1 and availability losses on PRESS-1. Approved actions aim to eliminate 421.2 minutes of weekly "UNKNOWN" stops and reduce the CNC-1 scrap rate. Total weekly savings are estimated at 421.2 minutes of downtime, with total yearly savings of 21,902.4 minutes.

## 2. Main losses found
| Issue | Machine | Impact |
| :--- | :--- | :--- |
| High scrap rate | CNC-1 | 9.02% weekly scrap rate (spiking to 15.15% on Thursday) |
| Excessive unknown stops | PRESS-1 | 421.2 minutes of 'UNKNOWN' stop time |

## 3. Root causes
* **CNC-1:** Missing post-tool-change first-piece verification step after the T3 cutting tool was replaced.
* **PRESS-1:** Material from Supplier B (batch B-17) causes sheets to stick to the die, and there is no dedicated stop code for these jams.

## 4. Approved actions
| Action | Owner | Effort | Savings per year | KPI |
| :--- | :--- | :--- | :--- | :--- |
| Introduce standard-work first-article inspection after tool replacement and add to daily startup checklist. | production supervisor (with CNC-1 operator) | low | N/A | CNC-1 scrap rate (%/week) and % of tool changes with logged approval |
| Add 'DIE_JAM / MATERIAL_STICK' stop code and resolve material sticking issue with Supplier B or via die adjustment. | maintenance and production supervisor | low | 21,902.4 min | PRESS-1 'UNKNOWN' stop minutes/week and PRESS-1 availability rate |

## 5. Actions not approved
None

## 6. How to follow up
Next week, we will monitor the CNC-1 scrap rate (targeting ~0.7% and quality $\ge$ 99%) and the frequency of logged first-piece approvals. For PRESS-1, we will track 'UNKNOWN' stop minutes (targeting 0), the availability rate, and the jam count using the new DIE_JAM code.

## 7. Method and limits
This report is based on one week of data. Figures are estimates for internal use. Real Finnish electricity prices were used where applicable, but CO2 data is not available.