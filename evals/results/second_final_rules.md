# Evaluation: final set, Rules only (no AI)

2026-12-27T21:19:04+00:00. Code `ed4e5446993d`.

| Metric | Target | Run 1 |
|---|---|---|
| recall | ≥ 85.0% | 82.7% (369/446) **miss** |
| precision | ≥ 90.0% | 91.1% (369/405) pass |
| repair rate | ≥ 95.0% | 100.0% (237/237) pass |
| preservation | ≥ 99.5% | 100.0% (14638/14638) pass |
| unapproved changes | 0 | 0 pass |
| original preserved | ≥ 100.0% | 100.0% (10/10) pass |
| logged | ≥ 100.0% | 100.0% (118/118) pass |
| missed repairs | reported | 62 |
| false repair proposals | reported | 0 |
| false findings on clean files | reported | 36 |

**Result: targets NOT met.**


## Defects found by type

| Type | Run 1 |
|---|---|
| category variant | 39/96 |
| category variant/meaning | 0/57 |
| category variant/spelling | 39/39 |
| date format | 40/41 |
| date format/ambiguous | 8/8 |
| date format/clear | 32/33 |
| disguised null | 37/38 |
| disguised null/placeholder | 37/38 |
| duplicate key | 10/16 |
| duplicate key/reused | 10/16 |
| duplicate row | 24/24 |
| duplicate row/copy | 24/24 |
| encoding | 20/20 |
| encoding/mojibake | 20/20 |
| invalid date | 11/11 |
| invalid date/impossible | 11/11 |
| missing value | 74/80, 36 false |
| missing value/empty | 74/80 |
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
