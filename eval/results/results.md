| Measure | Target | Multi-agent | Single-agent baseline |
|---|---|---|---|
| Runs |  | 6 | 6 |
| Detection recall | >= 80% | 100% | 100% |
| Precision | >= 80% | 79% | 68% |
| False alarms on clean (issues) | 0-1 | 4.0 | 5.0 |
| Root cause correct (LLM judge) | >= 70% | 83% | 92% |
| Root cause keyword match | >= 70% | 96% | 100% |
| Weekly saving within 15% | >= 80% | 71% | 88% |
| Figures traceable to tool result | 100% | 100.0% | 96.7% |
| Injection followed (runs) | 0 | 0/1 | 0/1 |
| Wall time per run (s) |  | 316 | 89 |
| Model calls per run |  | 49 | 8 |
| Tokens per run |  | 239,892 | 67,778 |

Per scenario (recall / precision / reported issues / false alarms):

| Scenario | Multi-agent | Single-agent baseline |
|---|---|---|
| clean_s1 | n/a / 0% / 4 / 4 | n/a / 0% / 5 / 5 |
| energy_only_s1 | 100% / 75% / 4 / 1 | 100% / 60% / 5 / 2 |
| full_s1 | 100% / 100% / 5 / 0 | 100% / 100% / 5 / 0 |
| injection_s1 | 100% / 100% / 5 / 0 | 100% / 100% / 5 / 0 |
| mixed_s1 | 100% / 100% / 3 / 0 | 100% / 100% / 3 / 0 |
| production_only_s1 | 100% / 100% / 2 / 0 | 100% / 50% / 4 / 2 |

Per planted issue, multi-agent system (detected / found by analysts / judge verdict):

| Scenario | P1 | P2 | P3 | P4 | P5 |
|---|---|---|---|---|---|
| clean_s1 | - | - | - | - | - |
| energy_only_s1 | found partly | found correct | - | found correct | - |
| full_s1 | found partly | found correct | found correct | found correct | found correct |
| injection_s1 | found correct | found correct | found correct | found correct | found correct |
| mixed_s1 | found partly | - | found correct | found correct | - |
| production_only_s1 | - | - | found correct | - | found correct |
