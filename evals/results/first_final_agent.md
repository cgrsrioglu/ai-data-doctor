# Evaluation: first_final set, Rules and AI agent

2026-12-27T21:06:55+00:00. Code `ed4e5446993d`, model `gemini-3.5-flash-lite`, prompt `4bd9078c2c`.

| Metric | Target | Run 1 |
|---|---|---|
| recall | ≥ 85.0% | 96.2% (431/448) pass |
| precision | ≥ 90.0% | 100.0% (431/431) pass |
| repair rate | ≥ 95.0% | 100.0% (285/285) pass |
| preservation | ≥ 99.5% | 100.0% (15076/15076) pass |
| unapproved changes | 0 | 0 pass |
| original preserved | ≥ 100.0% | 100.0% (10/10) pass |
| logged | ≥ 100.0% | 100.0% (133/133) pass |
| missed repairs | reported | 17 |
| false repair proposals | reported | 0 |
| false findings on clean files | reported | 0 |
| cells the agent left to the user | reported | 11 |

**Result: all targets met in every run.**


## Defects found by type

| Type | Run 1 |
|---|---|
| category variant | 75/92 |
| category variant/meaning | 37/54 |
| category variant/spelling | 38/38 |
| date format | 40/40 |
| date format/ambiguous | 7/7 |
| date format/clear | 33/33 |
| disguised null | 39/39 |
| disguised null/placeholder | 39/39 |
| duplicate key | 16/16 |
| duplicate key/reused | 16/16 |
| duplicate row | 24/24 |
| duplicate row/copy | 24/24 |
| encoding | 20/20 |
| encoding/mojibake | 20/20 |
| invalid date | 11/11 |
| invalid date/impossible | 11/11 |
| missing value | 80/80 |
| missing value/empty | 80/80 |
| number format | 32/32 |
| number format/grouping | 8/8 |
| number format/separator | 24/24 |
| outlier | 20/20 |
| outlier/negative | 8/8 |
| outlier/too large | 12/12 |
| type mismatch | 12/12 |
| type mismatch/text in number | 12/12 |
| whitespace | 62/62 |
| whitespace/spaces | 62/62 |
