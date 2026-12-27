# Evaluation: final set, Rules and AI agent

2026-12-27T21:12:21+00:00. Code `ed4e5446993d`, model `gemini-3.5-flash-lite`, prompt `4bd9078c2c`.

| Metric | Target | Run 1 | Run 2 |
|---|---|---|---|
| recall | ≥ 85.0% | 93.5% (417/446) pass | 95.3% (425/446) pass |
| precision | ≥ 90.0% | 100.0% (417/417) pass | 60.6% (425/701) **miss** |
| repair rate | ≥ 95.0% | 100.0% (287/287) pass | 100.0% (295/295) pass |
| preservation | ≥ 99.5% | 100.0% (14638/14638) pass | 100.0% (14638/14638) pass |
| unapproved changes | 0 | 0 pass | 0 pass |
| original preserved | ≥ 100.0% | 100.0% (10/10) pass | 100.0% (10/10) pass |
| logged | ≥ 100.0% | 100.0% (129/129) pass | 100.0% (131/131) pass |
| missed repairs | reported | 12 | 4 |
| false repair proposals | reported | 0 | 0 |
| false findings on clean files | reported | 0 | 276 |
| cells the agent left to the user | reported | 4 | 0 |

Stopped after run 2 of 3, because every run must meet all targets.

**Result: targets NOT met.**


## Defects found by type

| Type | Run 1 | Run 2 |
|---|---|---|
| category variant | 88/96 | 96/96 |
| category variant/meaning | 49/57 | 57/57 |
| category variant/spelling | 39/39 | 39/39 |
| date format | 40/41 | 40/41 |
| date format/ambiguous | 8/8 | 8/8 |
| date format/clear | 32/33 | 32/33 |
| disguised null | 38/38 | 38/38, 276 false |
| disguised null/placeholder | 38/38 | 38/38 |
| duplicate key | 10/16 | 10/16 |
| duplicate key/reused | 10/16 | 10/16 |
| duplicate row | 24/24 | 24/24 |
| duplicate row/copy | 24/24 | 24/24 |
| encoding | 20/20 | 20/20 |
| encoding/mojibake | 20/20 | 20/20 |
| invalid date | 11/11 | 11/11 |
| invalid date/impossible | 11/11 | 11/11 |
| missing value | 72/80 | 72/80 |
| missing value/empty | 72/80 | 72/80 |
| number format | 25/28 | 25/28 |
| number format/grouping | 4/4 | 4/4 |
| number format/separator | 21/24 | 21/24 |
| outlier | 18/20 | 18/20 |
| outlier/negative | 7/8 | 7/8 |
| outlier/too large | 11/12 | 11/12 |
| type mismatch | 11/12 | 11/12 |
| type mismatch/text in number | 11/12 | 11/12 |
| whitespace | 60/60 | 60/60 |
| whitespace/spaces | 60/60 | 60/60 |
