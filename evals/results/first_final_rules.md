# Evaluation: final set, Rules only (no AI)

2026-12-27T20:51:13+00:00. Code `4366f9e4b020`.

| Metric | Target | Run 1 |
|---|---|---|
| recall | ≥ 85.0% | 86.4% (387/448) pass |
| precision | ≥ 90.0% | 78.8% (387/491) **miss** |
| repair rate | ≥ 95.0% | 100.0% (243/243) pass |
| preservation | ≥ 99.5% | 100.0% (15076/15076) pass |
| unapproved changes | 0 | 0 pass |
| original preserved | ≥ 100.0% | 100.0% (10/10) pass |
| logged | ≥ 100.0% | 100.0% (117/117) pass |
| missed repairs | reported | 59 |
| false repair proposals | reported | 0 |
| false findings on clean files | reported | 40 |

**Result: targets NOT met.**


## Defects found by type

| Type | Run 1 |
|---|---|
| category variant | 38/92 |
| category variant/meaning | 0/54 |
| category variant/spelling | 38/38 |
| date format | 40/40 |
| date format/ambiguous | 7/7 |
| date format/clear | 33/33 |
| disguised null | 34/39 |
| disguised null/placeholder | 34/39 |
| duplicate key | 16/16 |
| duplicate key/reused | 16/16 |
| duplicate row | 24/24 |
| duplicate row/copy | 24/24 |
| encoding | 20/20 |
| encoding/mojibake | 20/20 |
| invalid date | 11/11 |
| invalid date/impossible | 11/11 |
| missing value | 78/80, 104 false |
| missing value/empty | 78/80 |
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
