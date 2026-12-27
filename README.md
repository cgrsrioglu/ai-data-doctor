# AI Data Doctor

An AI data quality and repair agent for CSV and Excel files. It finds problems, shows the evidence, proposes repairs
and applies only what you approve. Your original file is never changed.

> **Status: in development.** The app, the rules and the tests work. The AI agent has been tested only against a local
> fake LLM server. It has **not yet been tested or measured with a real model**, and the video demo has not been made.

## The problem

Data arrives with mixed date formats, broken letters, repeated rows and five spellings of the same city. Checking
every file by hand is slow and repetitive. Asking a chatbot to "clean this file" is risky, because you cannot see what
it changed or invented.

AI Data Doctor separates judgement from action. Tested functions do the repairs. The AI only investigates and suggests.
You decide.

## Quick start

1. Install [uv](https://docs.astral.sh/uv/getting-started/installation/). It installs Python 3.13 and all packages for you.
2. Download this repository and open a terminal in its folder.
3. Run:

```
uv run ai-data-doctor
```

Your browser opens at `http://127.0.0.1:8765`. Choose one of the sample files to try it.

### Turn on the AI review (optional)

Without a key the app runs in **rules-only mode**, and says so.

1. Create a free key in [Google AI Studio](https://aistudio.google.com/apikey).
2. Copy `.env.example` to `.env`.
3. Add the key after `LLM_API_KEY=` and start the app again.

| Variable | Meaning | Default |
|---|---|---|
| `LLM_API_KEY` | Key of your AI provider | none: rules-only mode |
| `LLM_MODEL` | Model name | `gemini-3.5-flash-lite` |
| `LLM_BASE_URL` | Address of an OpenAI-compatible provider | Google Gemini |
| `LLM_FALLBACK_MODELS` | Models to try next, separated by commas | none |
| `LLM_TIMEOUT_SECONDS`, `LLM_MAX_RETRIES` | Error handling | 60, 3 |
| `LLM_REQUESTS_PER_MINUTE`, `LLM_REQUESTS_PER_DAY` | Your provider's limits, per model | 15, 500 |
| `APP_PORT`, `APP_DATA_DIR` | Port and local data folder | 8765, `.data` |

Other OpenAI-compatible providers with tool calling should work, but have not been tested.

## What it does

- Reads CSV and `.xlsx` files with Turkish or English data.
- Profiles each column: type, empty cells, patterns and possible keys.
- Finds 12 kinds of problems: missing values, placeholders such as `N/A`, repeated rows and keys, mixed date and
  number formats, impossible dates, wrong value types, damaged letters, extra spaces, category spellings and outliers.
- Explains every finding and marks each repair as safe, risky or in need of your choice.
- Shows changes before and after, with history and undo.
- Reads the repaired file back and checks that every change was approved.
- Calculates a Data Quality Score and creates a report.

## How it works

```mermaid
flowchart LR
    UI["Web interface"] <--> SVC["Session service"]
    SVC --> ENG["Data engine<br/>profile, detect, score"]
    SVC --> AG["AI agent"]
    AG -->|"read and suggest tools"| ENG
    AG --> PG["Privacy gate"] --> LLM["LLM provider"]
    UI -->|"your approval"| GUARD["Approval guard"] --> REP["Tested repair functions"]
    REP --> VER["Verification and report"]
    SVC --> DB[("SQLite<br/>history, memory, traces")]
    EVAL["Evaluation harness"] --> SVC
```

1. Rules analyse the file on your computer.
2. You see exactly what would be sent to the AI, and can withhold the values of any column.
3. The agent judges unclear cases and looks for problems that rules cannot see, such as `İST` for `İstanbul`.
4. If the evidence is weak, the agent leaves the question to you and suggests no repair.
5. You approve or reject each repair. Only safe repairs can be approved together.
6. The guard checks the approval, and a tested function changes a copy.

If the AI fails or its quota runs out, its unfinished work is discarded and the result is labelled as rules only.

## Course topics

| Area | Topic | Where | Why |
|---|---|---|---|
| Context | System Prompt | `agent/prompt.py` | Sets the role, evidence rules and the treatment of file content as data |
| Context | Context Engineering | `agent/privacy.py` | Sends a compact profile in place of rows, which saves tokens and protects data |
| Context | Memory | `store/db.py` | Suggests repairs you saved earlier; they still need approval |
| Action | Agents | `agent/runner.py` | Investigates in several steps, with limits |
| Action | Tools / Tool Calling | `agent/tools.py` | Validated tools that read, suggest or dismiss; decisions that contradict the data are refused |
| Control | Hooks (approval guard) | `guard.py` | Runs before every repair and stops unapproved changes |
| Control | Observability | "AI activity" tab | Shows every request, tool call, duration and token count |
| Control | **Evaluation and Harness (in depth)** | `evals/` | Measures the whole product against known answers |

## Evaluation

The harness creates clean synthetic files, damages them in recorded ways and runs the real product on them. Because the
answers are known, scoring is automatic. Every suggested repair is approved, including wrong ones, so mistakes show up as
damage. Definitions and targets were fixed in [INTENT.md](INTENT.md) before development.

**Results so far:** the final evaluation has not been run. During development, the **rules without AI** reached this on
the small development set (4 files, 167 defects). It was used for tuning, so it is not a final result.

| Metric | Target | Rules only, development set |
|---|---|---|
| Recall | ≥ 85% | 85.0% (142/167) |
| Precision | ≥ 90% | 100% (142/142) |
| Correct repairs | ≥ 95% | 100% (87/87) |
| Healthy cells preserved | ≥ 99.5% | 100% (4,522/4,522) |
| Unapproved changes | 0 | 0 |
| Original preserved | 100% | 100% (4/4) |
| Operations logged | 100% | 100% (42/42) |

The rules found **none** of the 19 category values that need understanding, such as abbreviations and translations.
That is the agent's job.

```
uv run python -m evals.run --mode rules
uv run python -m evals.run --mode agent
```

## Data Quality Score

`score = 100 × Σ(weight × passed ÷ applicable) ÷ Σ(weight)`

| Dimension | Weight | Counts as failed |
|---|---|---|
| Validity | 30 | Impossible dates, wrong value types, damaged letters |
| Completeness | 25 | Empty cells and placeholders, except in columns that are often empty |
| Consistency | 25 | Extra spaces, spellings, mixed date and number formats |
| Uniqueness | 20 | Repeated rows and keys |

The score uses rules only; the AI has no influence. A dimension with nothing to check is `N/A` and left out. Outliers are
shown separately because they may be correct. The weights are a design choice, not a standard.

## Privacy and security

- The app runs on your computer and accepts connections from it only.
- The AI receives column names, statistics, patterns and the values of category columns. The full file is not sent.
- Emails, account numbers and long numbers are masked. Masking can miss things, so check the preview.
- **Free Gemini plans may use what is sent to improve Google's products. Do not use them with sensitive files.**
- Uploaded files and history stay in `.data` until you delete them in the app.
- The agent has no tool that can change data, even if text in a file tries to instruct it.

## Known limits

- Files up to 25 MB, 200,000 rows and 200 columns.
- CSV files must be UTF-8, UTF-16 or Turkish Windows text (Windows-1254).
- The first filled row of an Excel sheet is used as the header.
- Repaired CSV files may use quotation marks differently, and blank lines are removed.
- `.xls`, macro workbooks and formula repair are not supported.
- These Excel features may be lost or changed, so the app **blocks repair until you accept the risk**: formulas (stored
  results stay empty until Excel recalculates), charts, shapes, images, tables, pivot tables, comments, slicers, form
  controls, conditional formatting, data validation, links to other workbooks and newer features such as sparklines.
  Other features may exist that the app does not recognise.
- The evaluation uses synthetic data and does not guarantee the same results on every real file.

## Video demo

Not made yet.

## Technology

Python 3.13, FastAPI, pandas, openpyxl, Pydantic, SQLite, the `openai` client library, and plain HTML, CSS and JavaScript.
Exact versions are in `pyproject.toml` and `uv.lock`.

## License

[MIT](LICENSE)
