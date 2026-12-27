# INTENT: AI Data Doctor

**An AI data quality and repair agent for CSV and Excel files.**

> Status: **APPROVED by the project owner on 2026-12-27**, before any application code. This version includes the changes requested with that approval.
> Later changes to scope or thresholds are recorded in `PROGRESS.md` with a reason. They are never edited silently.

## 1. Why this project exists

Data engineering work involves checking data that arrives from many different sources: its data types, uniqueness, null values, date formats and overall consistency. Done by hand, these checks take time and turn into the same repetitive work for every new file.

This project automates that process with an application that is reliable and whose results can be measured.

## 2. What it is

AI Data Doctor is more than a cleaning script. For each file, the agent:

1. **Explores** the data and builds a profile.
2. **Diagnoses** quality problems.
3. **Collects evidence** for each finding.
4. **Plans** repairs and states the risk of each one.
5. **Asks** the user for approval.
6. **Applies** only the approved repairs, to a copy, using predefined and tested functions.
7. **Verifies** the result and reports what changed.

**The central design rule:** the LLM investigates, prioritises, explains and proposes. It never edits data and never runs code it has written. It can only choose from a fixed catalogue of tested operations with validated parameters.

## 3. Who it is for

| User | What they need |
|---|---|
| Data engineers | A fast check of an unfamiliar file: types, candidate keys, consistency |
| Data analysts | Trustworthy input, with a record of what was changed and why |
| CSV/Excel users with limited technical knowledge | Plain-language explanations and safe repairs without writing code |

## 4. What it must do

### Input and analysis
- Read CSV and Excel (`.xlsx`) files containing Turkish or English data.
- Profile every column automatically.
- Analyse the schema, data types, uniqueness and potential primary keys.
- Detect these problem types:
  - null values, including disguised ones such as `N/A`, `-` or `yok`
  - duplicate rows and duplicate key values
  - mixed or invalid dates
  - mixed number formats, such as `1.234,56` and `1,234.56`
  - values that do not match the column's type
  - encoding damage, including broken Turkish characters
  - whitespace problems
  - inconsistent category spellings, such as `Istanbul`, `İST` and `istanbul`
  - outliers

### Diagnosis and repair
- Give every finding its evidence, an explanation and a suggested repair, or say clearly that no safe repair exists.
- Mark each repair as **safe**, **risky** or **ambiguous**.
- Apply nothing without approval. Safe repairs may be approved together. Risky and ambiguous repairs are approved one by one.
- Never guess. A missing value, an outlier or a date such as `03/04/2026` with no supporting evidence is flagged for the user, not silently "fixed".
- Keep the original file unchanged.

### Results
- Compare the data before and after repair.
- Calculate a **Data Quality Score** with a documented, deterministic formula. The LLM does not produce or influence the score calculation.
- Offer the cleaned file and a quality and change report for download.
- Keep a history of operations, with undo where possible.
- Show the agent's tool calls and steps.

### Product
- A modern, professional interface in English.
- An automatic evaluation harness.
- Startup with a single documented command.

## 5. How Excel files are handled

Changes are made to cells in a copy of the workbook. The workbook is not rebuilt from a table.

| Element | Approach |
|---|---|
| Sheets | All sheets are kept. The user chooses which ones to analyse; the others are not modified. |
| Formulas | Formula cells are read-only. A problem in a formula result is reported, never overwritten with a value. |
| Data types | Numbers, dates and text keep their types. Values change type only through an approved repair. Leading zeros in identifiers are preserved. |
| Row removal | Not offered where it could break formulas, tables or charts. Duplicates are flagged instead. |
| Content at risk | If the app detects content that may be lost or damaged, such as shapes, charts, tables or affected formulas, **repair is blocked by default**. Analysis still works. The user can continue only by explicitly accepting the listed risks, and that acceptance is logged. |

Unsupported Excel features are listed in the README. Detection covers the listed features; it is not a promise that every possible Excel feature is recognised.

The reason for blocking and for the row removal rule: the openpyxl documentation states that shapes are lost when an existing file is opened and saved, and that formulas, tables and charts are not adjusted when rows are deleted. Formula results may also need recalculating when the repaired file is opened in Excel. The final library choice belongs to the architecture stage.

## 6. Data sent to the LLM

- Analysis and repair run locally. The full file is never sent to the LLM.
- By default the LLM receives column names, types, statistics and anonymised value patterns, such as `99.99.9999` for a date.
- Actual values are sent only where a pattern is not enough, mainly to compare category spellings. They are capped in number, and values that look like personal data, such as emails, phone numbers and ID numbers, are masked first.
- The user sees a preview of the information before the first LLM call and can cancel. Anything the agent requests later stays within the limits shown in that preview, and the full record remains visible.
- Text inside a data file, including column and sheet names, is always treated as data and **never as instructions to the agent**.
- The repository, tests and demo contain only synthetic data. API keys stay in `.env`, which is never committed.

Masking reduces exposure but cannot guarantee that every sensitive value is recognised. The README will state this, along with the data-use terms of the chosen LLM provider.

## 7. Out of scope

- Live database connections
- Multi-user accounts
- Scheduled runs
- Formats other than CSV and `.xlsx`, including `.xls` and macro-enabled workbooks
- Editing or repairing Excel formulas
- Inventing missing values
- Running code written by the LLM

## 8. Success criteria

| # | Metric | Target |
|---|---|---|
| 1 | Recall | ≥ 85% |
| 2 | Precision | ≥ 90% |
| 3 | Correct repair rate for approved errors | ≥ 95% |
| 4 | Healthy cells preserved | ≥ 99.5% |
| 5 | Unapproved changes | 0 |
| 6 | Original file preserved | 100% |
| 7 | Applied operations logged | 100% |

## 9. How success is measured

### Method
Clean synthetic datasets are damaged on purpose by a seeded generator. The generator records every injected defect, so the correct answers are known in advance and scoring is automatic and repeatable. The LLM does not grade itself.

### Definitions

A **defect** is a location plus a problem type. The location is a cell for value problems, a row for duplicates and a column or file for wider problems. A finding is correct only when both parts match an injected defect.

| # | Calculation |
|---|---|
| 1. Recall | Injected defects found ÷ all injected defects |
| 2. Precision | Correct findings ÷ all findings |
| 3. Correct repair rate | Approved repairs of real defects that restore the original clean value ÷ all approved repairs of real defects |
| 4. Preservation | Undamaged cells unchanged after repair ÷ all undamaged cells. Wrongly deleting a row counts all its cells as lost. |
| 5. Unapproved changes | Differences between the original and repaired file that do not trace to an approved operation |
| 6. Original preserved | Runs where the original file's SHA-256 hash is identical before and after ÷ all runs |
| 7. Logging | Applied operations with a complete log entry ÷ all applied operations |

### Rules
- A repair proposed for healthy data counts as a failure, even if it is never applied. It lowers precision and is also reported separately as the **false repair proposal** count. If applied, it lowers preservation too.
- **A zero denominator is never a pass.** If a metric has nothing to measure, it is reported as `N/A` with the reason, and it does not count as 100%. A final test in which any of the seven metrics is `N/A` overall does not meet the success criteria.
- An agent that finds or repairs nothing therefore fails: its recall is 0%, and its repair rate is `N/A`. Repairable defects left without a proposal are reported as **missed repairs**.
- Clean files with no defects are scored by their number of false findings, where the expected result is 0.
- Totals are calculated from summed counts, not by averaging percentages across files. Counts are published next to every percentage.
- During evaluation, **every** proposed repair is approved automatically, including wrong ones. This makes metrics 3 and 4 a strict test. Metric 5 is also tested with repairs rejected or left undecided.
- Defects with no recoverable answer, such as deleted values, count towards recall and precision. For these, the correct behaviour is to flag and not repair. Any guessed repair counts as a failure in metric 3.
- Datasets include valid but unusual values as traps for false alarms.
- Development and final test datasets are separate. The final test set is not used for tuning.
- Results are reported overall and per problem type, so a weak area cannot hide behind an average.
- The agent is compared with a rules-only baseline to show what the AI actually adds.
- The final test is run three times. Every run is reported, and the target must be met by the **worst** run.
- Scenarios cover normal files, invalid and incomplete input, edge cases, LLM failures and instructions hidden inside data.

### Reporting
Raw results are stored in the repository and summarised in the README. Missed targets and failed tests are reported as they are. Tests that were not run are never shown as passed.

**Known limit:** synthetic defects do not represent every real-world file. The results show performance on the published test sets, not a guarantee for all data.

## 10. Definition of done

The project is complete when the features in section 4 work together, the evaluation results are published, another person can start the app from the README, and all seven official acceptance criteria are met, including the AI-made video demo.
