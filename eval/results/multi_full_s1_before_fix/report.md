# Lean and energy improvement report: Demo Factory (fictional), week starting 2026-11-23

## 1. Summary
This week's approved actions address critical availability and quality losses on PRESS-1 and CNC-1. The implemented measures aim to recover 421.2 min of production time per week and close a 5.8% quality gap on CNC-1. The total estimated annual savings amount to 21902.4 min.

## 2. Main losses found
| issue | machine | impact |
| :--- | :--- | :--- |
| High Unknown Stops | PRESS-1 | 421.2 min of production time lost |
| Degrading Quality | CNC-1 | 16.67% scrap rate on Friday |
| CNC-1 Quality Gap vs CNC-2 | CNC-1 | 5.8 percentage point quality gap |

## 3. Root causes
- PRESS-1: Un-categorized material jams caused by a new material batch (B-17, Supplier B) and a lack of a specific "MATERIAL_JAM" reason code in the system.
- CNC-1: New cutting tool T3 was returned to production without a first-piece/verification check, leading to out-of-tolerance parts.
- CNC-1: The replacement tool T3 is not matched or verified to the CNC program, causing higher scrap rates compared to the twin CNC-2.

## 4. Approved actions
| action | owner | effort | savings per year | KPI |
| :--- | :--- | :--- | :--- | :--- |
| Investigate Supplier B's sheet properties, open 8D/SCAR, add 'MATERIAL_JAM' reason code, and implement first-sheet trials. | Production supervisor (with Purchasing) | medium | 21902.4 min | Weekly unknown-stop minutes on PRESS-1 |
| Re-qualify tool T3, implement mandatory first-article verification after tool changes, and set scrap-rate alarm thresholds. | CNC operator / tooling technician (with Quality) | medium | 5.8 % (quality gap) | CNC-1 scrap rate per day and first-article pass rate |

## 5. Actions not approved
None.

## 6. How to follow up
Next week, the following KPIs must be monitored:
- Weekly unknown-stop minutes on PRESS-1.
- Jam stop rate after batch B-17.
- CNC-1 daily scrap rate.
- First-article pass rate after each tool change.

## 7. Method and limits
This report is based on one week of data. Figures are estimates for internal use. Real Finnish electricity prices were used for calculations where applicable. CO2 data is not available.