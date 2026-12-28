# Evaluation: final set, Rules only (no AI)

2026-12-28T08:24:04+00:00. Code `b0b9f9bf0b1e`.

| Metric | Target | Run 1 |
|---|---|---|
| recall | ≥ 85.0% | 82.9% (358/432) **miss** |
| precision | ≥ 90.0% | 90.9% (358/394) pass |
| repair rate | ≥ 95.0% | 100.0% (226/226) pass |
| preservation | ≥ 99.5% | 100.0% (14652/14652) pass |
| unapproved changes | 0 | 0 pass |
| original preserved | ≥ 100.0% | 100.0% (10/10) pass |
| logged | ≥ 100.0% | 100.0% (112/112) pass |
| missed repairs | reported | 59 |
| false repair proposals | reported | 0 |
| false findings on clean files | reported | 0 |

**Result: targets NOT met.**


## Defects found by type

| Type | Run 1 |
|---|---|
| category variant | 35/86 |
| category variant/meaning | 0/51 |
| category variant/spelling | 35/35 |
| date format | 41/41 |
| date format/ambiguous | 8/8 |
| date format/clear | 33/33 |
| disguised null | 34/39 |
| disguised null/placeholder | 34/39 |
| duplicate key | 8/16 |
| duplicate key/reused | 8/16 |
| duplicate row | 24/24 |
| duplicate row/copy | 24/24 |
| encoding | 12/12 |
| encoding/mojibake | 12/12 |
| invalid date | 11/11 |
| invalid date/impossible | 11/11 |
| missing value | 78/82, 36 false |
| missing value/empty | 78/82 |
| number format | 26/29 |
| number format/grouping | 5/5 |
| number format/separator | 21/24 |
| outlier | 17/19 |
| outlier/negative | 7/8 |
| outlier/too large | 10/11 |
| type mismatch | 10/11 |
| type mismatch/text in number | 10/11 |
| whitespace | 62/62 |
| whitespace/spaces | 62/62 |
