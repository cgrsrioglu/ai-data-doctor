# Evaluation: development set, Rules and AI agent

2026-12-27T21:02:54+00:00. Code `1b4ef10e670e`, model `gemini-3.5-flash-lite`, prompt `ced579daad`.

| Metric | Target | Run 1 |
|---|---|---|
| recall | ≥ 85.0% | 92.8% (155/167) pass |
| precision | ≥ 90.0% | 100.0% (155/155) pass |
| repair rate | ≥ 95.0% | 100.0% (98/98) pass |
| preservation | ≥ 99.5% | 100.0% (4522/4522) pass |
| unapproved changes | 0 | 0 pass |
| original preserved | ≥ 100.0% | 100.0% (4/4) pass |
| logged | ≥ 100.0% | 100.0% (46/46) pass |
| missed repairs | reported | 10 |
| false repair proposals | reported | 0 |
| false findings on clean files | reported | 0 |
| cells the agent left to the user | reported | 12 |

**Result: all targets met in every run.**


## Defects found by type

| Type | Run 1 |
|---|---|
| category variant | 20/30 |
| category variant/meaning | 9/19 |
| category variant/spelling | 11/11 |
| date format | 20/20 |
| date format/ambiguous | 5/5 |
| date format/clear | 15/15 |
| disguised null | 14/14 |
| disguised null/placeholder | 14/14 |
| duplicate key | 6/6 |
| duplicate key/reused | 6/6 |
| duplicate row | 9/9 |
| duplicate row/copy | 9/9 |
| encoding | 8/8 |
| encoding/mojibake | 8/8 |
| invalid date | 5/5 |
| invalid date/impossible | 5/5 |
| missing value | 28/30 |
| missing value/empty | 28/30 |
| number format | 10/10 |
| number format/grouping | 1/1 |
| number format/separator | 9/9 |
| outlier | 8/8 |
| outlier/negative | 3/3 |
| outlier/too large | 5/5 |
| type mismatch | 5/5 |
| type mismatch/text in number | 5/5 |
| whitespace | 22/22 |
| whitespace/spaces | 22/22 |
