# Evaluation: second_final set, Rules and AI agent

2026-12-27T21:23:17+00:00. Code `7c38065eaa4b`, model `gemini-3.5-flash-lite`, prompt `9fc83eb0b8`.

| Metric | Target | Run 1 |
|---|---|---|
| recall | ≥ 85.0% | 95.7% (427/446) pass |
| precision | ≥ 90.0% | 100.0% (427/427) pass |
| repair rate | ≥ 95.0% | 100.0% (289/289) pass |
| preservation | ≥ 99.5% | 100.0% (14638/14638) pass |
| unapproved changes | 0 | 0 pass |
| original preserved | ≥ 100.0% | 100.0% (10/10) pass |
| logged | ≥ 100.0% | 100.0% (130/130) pass |
| missed repairs | reported | 10 |
| false repair proposals | reported | 0 |
| false findings on clean files | reported | 0 |
| cells the agent left to the user | reported | 0 |

**Result: all targets met in every run.**


## Defects found by type

| Type | Run 1 |
|---|---|
| category variant | 90/96 |
| category variant/meaning | 51/57 |
| category variant/spelling | 39/39 |
| date format | 40/41 |
| date format/ambiguous | 8/8 |
| date format/clear | 32/33 |
| disguised null | 38/38 |
| disguised null/placeholder | 38/38 |
| duplicate key | 10/16 |
| duplicate key/reused | 10/16 |
| duplicate row | 24/24 |
| duplicate row/copy | 24/24 |
| encoding | 20/20 |
| encoding/mojibake | 20/20 |
| invalid date | 11/11 |
| invalid date/impossible | 11/11 |
| missing value | 80/80 |
| missing value/empty | 80/80 |
| number format | 25/28 |
| number format/grouping | 4/4 |
| number format/separator | 21/24 |
| outlier | 18/20 |
| outlier/negative | 7/8 |
| outlier/too large | 11/12 |
| type mismatch | 11/12 |
| type mismatch/text in number | 11/12 |
| whitespace | 60/60 |
| whitespace/spaces | 60/60 |
