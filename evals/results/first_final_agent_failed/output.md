# First final evaluation with the AI agent: FAILED

Unedited output of `python -m evals.run --mode agent --set final --runs 3`, 2026-12-27, commit bf9bf75, model gemini-3.5-flash-lite.
Every run must meet all targets. Run 1 missed the precision target, so runs 2 and 3 were stopped to save the daily
free quota, and no totals were calculated. The set is now called `first_final` and is no longer unseen. It is now a regression test.

The folder `traces` holds the complete agent traces of run 1 for all ten files. Run 2 had not finished any file.

```
10 files, 448 defects, mode: agent
  run 1 loans_tr.csv: recall 100.0%  precision 30.8%  repair_rate 100.0%  preservation 100.0%  unapproved_changes 0  logged 100.0%
  run 1 events_en.csv: recall 100.0%  precision 100.0%  repair_rate 100.0%  preservation 100.0%  unapproved_changes 0  logged 100.0%
  run 1 meters_tr.xlsx: recall 100.0%  precision 100.0%  repair_rate 100.0%  preservation 100.0%  unapproved_changes 0  logged 100.0%
  run 1 repairs_en.csv: recall 94.5%  precision 59.8%  repair_rate 97.0%  preservation 100.0%  unapproved_changes 0  logged 100.0%
  run 1 instruments_en.xlsx: recall 94.1%  precision 100.0%  repair_rate 100.0%  preservation 100.0%  unapproved_changes 0  logged 100.0%
  run 1 donations_tr.csv: recall 96.6%  precision 100.0%  repair_rate 92.7%  preservation 100.0%  unapproved_changes 0  logged 100.0%
  run 1 bookings_en.csv: recall 100.0%  precision 100.0%  repair_rate 100.0%  preservation 100.0%  unapproved_changes 0  logged 100.0%
  run 1 sensors_tr.csv: recall 100.0%  precision 100.0%  repair_rate 100.0%  preservation 100.0%  unapproved_changes 0  logged 100.0%
  run 1 clean_loans_tr.csv: recall N/A  precision 0.0%  repair_rate N/A  preservation N/A  unapproved_changes N/A  logged N/A
  run 1 clean_events_en.csv: recall N/A  precision N/A  repair_rate N/A  preservation N/A  unapproved_changes N/A  logged N/A
```
