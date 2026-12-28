# Evaluation: final set, Rules and AI agent

2026-12-28T08:15:52+00:00. Code `b0b9f9bf0b1e`, model `gemini-3.5-flash-lite`, prompt `9fc83eb0b8`.

| Metric | Target | Run 1 | Run 2 | Run 3 |
|---|---|---|---|---|
| recall | ≥ 85.0% | 95.4% (412/432) pass | 93.3% (403/432) pass | 94.2% (407/432) pass |
| precision | ≥ 90.0% | 100.0% (412/412) pass | 100.0% (403/403) pass | 100.0% (407/407) pass |
| repair rate | ≥ 95.0% | 100.0% (278/278) pass | 100.0% (275/275) pass | 100.0% (279/279) pass |
| preservation | ≥ 99.5% | 100.0% (14652/14652) pass | 100.0% (14652/14652) pass | 100.0% (14652/14652) pass |
| unapproved changes | 0 | 0 pass | 0 pass | 0 pass |
| original preserved | ≥ 100.0% | 100.0% (10/10) pass | 100.0% (10/10) pass | 100.0% (10/10) pass |
| logged | ≥ 100.0% | 100.0% (130/130) pass | 100.0% (129/129) pass | 100.0% (129/129) pass |
| missed repairs | reported | 7 | 10 | 6 |
| false repair proposals | reported | 0 | 0 | 0 |
| false findings on clean files | reported | 0 | 0 | 0 |
| cells the agent left to the user | reported | 3 | 2 | 5 |

**Result: all targets met in every run.**


## Defects found by type

| Type | Run 1 | Run 2 | Run 3 |
|---|---|---|---|
| category variant | 82/86 | 80/86 | 84/86 |
| category variant/meaning | 47/51 | 45/51 | 49/51 |
| category variant/spelling | 35/35 | 35/35 | 35/35 |
| date format | 41/41 | 41/41 | 41/41 |
| date format/ambiguous | 8/8 | 8/8 | 8/8 |
| date format/clear | 33/33 | 33/33 | 33/33 |
| disguised null | 39/39 | 38/39 | 38/39 |
| disguised null/placeholder | 39/39 | 38/39 | 38/39 |
| duplicate key | 8/16 | 8/16 | 8/16 |
| duplicate key/reused | 8/16 | 8/16 | 8/16 |
| duplicate row | 24/24 | 24/24 | 24/24 |
| duplicate row/copy | 24/24 | 24/24 | 24/24 |
| encoding | 12/12 | 12/12 | 12/12 |
| encoding/mojibake | 12/12 | 12/12 | 12/12 |
| invalid date | 11/11 | 11/11 | 11/11 |
| invalid date/impossible | 11/11 | 11/11 | 11/11 |
| missing value | 80/82 | 74/82 | 74/82 |
| missing value/empty | 80/82 | 74/82 | 74/82 |
| number format | 26/29 | 26/29 | 26/29 |
| number format/grouping | 5/5 | 5/5 | 5/5 |
| number format/separator | 21/24 | 21/24 | 21/24 |
| outlier | 17/19 | 17/19 | 17/19 |
| outlier/negative | 7/8 | 7/8 | 7/8 |
| outlier/too large | 10/11 | 10/11 | 10/11 |
| type mismatch | 10/11 | 10/11 | 10/11 |
| type mismatch/text in number | 10/11 | 10/11 | 10/11 |
| whitespace | 62/62 | 62/62 | 62/62 |
| whitespace/spaces | 62/62 | 62/62 | 62/62 |
