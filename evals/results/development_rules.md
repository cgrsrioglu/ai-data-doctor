# Evaluation: development set, Rules only (no AI)

2026-12-27T21:29:33+00:00. Code `7c38065eaa4b`.

| Metric | Target | Run 1 |
|---|---|---|
| recall | ≥ 85.0% | 85.0% (142/167) pass |
| precision | ≥ 90.0% | 100.0% (142/142) pass |
| repair rate | ≥ 95.0% | 100.0% (87/87) pass |
| preservation | ≥ 99.5% | 100.0% (4522/4522) pass |
| unapproved changes | 0 | 0 pass |
| original preserved | ≥ 100.0% | 100.0% (4/4) pass |
| logged | ≥ 100.0% | 100.0% (42/42) pass |
| missed repairs | reported | 21 |
| false repair proposals | reported | 0 |
| false findings on clean files | reported | 0 |

**Result: all targets met in every run.**


## Defects found by type

| Type | Run 1 |
|---|---|
| category variant | 11/30 |
| category variant/meaning | 0/19 |
| category variant/spelling | 11/11 |
| date format | 20/20 |
| date format/ambiguous | 5/5 |
| date format/clear | 15/15 |
| disguised null | 12/14 |
| disguised null/placeholder | 12/14 |
| duplicate key | 6/6 |
| duplicate key/reused | 6/6 |
| duplicate row | 9/9 |
| duplicate row/copy | 9/9 |
| encoding | 8/8 |
| encoding/mojibake | 8/8 |
| invalid date | 5/5 |
| invalid date/impossible | 5/5 |
| missing value | 26/30 |
| missing value/empty | 26/30 |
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
