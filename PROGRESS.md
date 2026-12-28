# PROGRESS: AI Data Doctor

A running record of plans, decisions, failures and results. Updated as work happens, not reconstructed at the end.

## Current status

| Stage | Status |
|---|---|
| 1. Idea and `INTENT.md` | Approved 2026-12-27 |
| 2. Architecture and plan | Approved 2026-12-27 |
| 3. Project setup | Done |
| 4. Development | Done, tested with the real model |
| 5. Testing and evaluation | Tests pass. Two evaluations on unseen files failed. The third met all targets in three runs |
| 6. AI video demo | Recorded with the real app and model, updated with the third evaluation |
| 7. GitHub and delivery | In progress |

Sections 1 to 13 are the approved plan. Where the product now differs, the change is listed in section 14.

### Acceptance criteria

| Criterion | Status | Open work |
|---|---|---|
| MUST-01 Real need | Met | |
| MUST-02 Product with 3+ components | Met | |
| MUST-03 Context, Action, Control | Met | |
| MUST-04 Others can run it | Met: a copy cloned from GitHub started | |
| MUST-05 Measured result | Met: measured, stored and summarised, including the failures | |
| MUST-06 Documentation | Met | |
| MUST-07 Security | Met: all Git objects scanned before each push | |

---

## 1. Architecture

One local Python process serves the interface, runs the agent and stores the data. There is no separate database server, frontend build or container.

```mermaid
flowchart LR
    UI["Web UI"] <--> API["FastAPI"]
    API --> ENG["Data engine<br/>profile, detect, score"]
    API --> AG["Agent"]
    AG -->|"read and propose tools"| ENG
    AG --> PG["Privacy gate"]
    PG --> LLM["LLM provider"]
    UI -->|"user approval"| GUARD["Approval guard"]
    GUARD --> REP["Repair functions"]
    REP --> VER["Verification and report"]
    API --> DB[("SQLite<br/>history, memory, traces")]
    EVAL["Evaluation harness"] --> AG
    EVAL --> GUARD
```

| Component | Responsibility |
|---|---|
| Web UI | Upload, data preview for the LLM, findings, approvals, comparison, trace |
| Data engine | Reading, profiling, detection, repair, scoring and verification. Works without an LLM. |
| Agent | Investigates, judges ambiguous cases, explains and proposes repairs |
| Privacy gate | The only path to the LLM. Applies masking and limits, and records what was sent. |
| Approval guard | The only path to the repair functions |
| SQLite store | Operation history, memory and traces |
| Evaluation harness | Creates damaged data, runs the real product code and scores it |

### Why an agent and not only rules

Rules reliably find a double space. They cannot reliably tell that `İST` means `Istanbul`, that `-` is a missing value in one column and valid in another, or that a unique column is not a meaningful key. The agent handles those judgements and rejects false alarms. The evaluation compares both versions, and the result is published even if the agent adds little.

## 2. Agent workflow

1. **Profile:** the engine profiles the file and runs all detectors locally.
2. **Preview:** the user sees the exact first message for the LLM and the limits on later requests, then continues or cancels.
3. **Investigate:** the agent calls tools to test its hypotheses.
4. **Propose:** the agent submits findings and repair proposals. Pydantic validates every argument, and the engine recalculates the evidence. Unsupported claims are rejected.
5. **Approve:** the user reviews proposals with sample before/after values.
6. **Apply:** the guard checks the approval and the repair runs on a copy.
7. **Verify:** detectors run again, and the original and repaired files are compared cell by cell.

| Agent tool | Purpose |
|---|---|
| `get_profile` | Column statistics and patterns |
| `inspect_column` | Detailed patterns for one column |
| `run_check` | Run one named detector with allowed parameters |
| `list_categories` | Capped and masked category values |
| `test_key` | Test whether columns form a unique key |
| `recall_preferences` | Read relevant earlier user decisions |
| `preview_repair` | Dry run; reports the effect without changing data |
| `submit_finding` | Record a finding |
| `propose_repair` | Record a proposal for the user |
| `finish` | End with a summary |

**There is no apply tool.** The agent cannot change data even if it is manipulated. It also has limits on steps, tokens and repeated calls. If the LLM fails, the app says so and continues with rules-only results. Without an API key, the app runs in a clearly labelled rules-only mode.

### Approval guard
An approval is tied to the file hash, operation, parameters and exact affected cells. If any of these change, the approval is no longer valid. Safe repairs can be approved together; risky and ambiguous ones need individual approval.

### History and undo
The repaired file is always rebuilt from the untouched original plus the active approved operations. Undo removes an operation and rebuilds. If a later operation depended on it, that operation needs approval again.

## 3. Course topics

| Area | Topic | Where and why |
|---|---|---|
| **Context** | System Prompt | Role, evidence rules, and the rule that file content is never an instruction |
| | Context Engineering | Compact profiles and patterns in place of raw rows; details only on request |
| | Memory | Earlier user decisions, such as preferred category spellings, reused as suggestions and never as automatic approval |
| **Action** | Agent | A multi-step loop that investigates before proposing |
| | Tool Calling | Typed, validated tools over the data engine |
| **Control** | Approval Guard (Hooks) | A check that runs before every repair and blocks unapproved ones |
| | Observability | Each step, tool call, duration, token count and error is recorded and shown |
| | **Evaluation (in depth)** | **Evaluation Harness**, see section 6 |

RAG and MCP are deliberately not used. The product has no document collection to search and no external tool that needs a protocol.

Users can view and delete memory. A category value is remembered only when the user chooses to save it.

## 4. Technology

Each version below was installed and tested together on Windows; see section 9.

| Technology | Version | Why |
|---|---|---|
| Python | 3.13 | Passed every check. 3.14 passed too, but 3.13 has been in use longer. |
| uv | 0.14.0 | Installs Python and locked packages, so one command can start the app |
| FastAPI, Uvicorn | 0.169.0, 0.58.0 | Upload and API layer; easy to test |
| HTML, CSS, JavaScript | Browser standard | Full design control with no Node.js or build step |
| pandas | 3.1.2 | Profiling and detection. All values are first read as text, so nothing is converted silently. |
| openpyxl, defusedxml | 3.1.5, 0.7.1 | Cell-level Excel editing; protection from malicious XML, as openpyxl recommends |
| charset-normalizer | 3.5.3 | Encoding detection |
| Pydantic | 2.14.4 | Validation of tool arguments |
| openai (client library) | 3.76.1 | One client for any OpenAI-compatible provider |
| SQLite | Included in Python | Storage without a server |
| pytest, Ruff, Playwright | 9.2.0, 0.17.8, 1.66.1 | Tests, code checks and browser tests; development only |

**LLM:** the default is `gemini-3.8-flash`. Its official page lists it as stable, with function calling, structured output and a free tier. Provider, address and model are set in `.env`, so OpenRouter, Ollama or LM Studio can be used if the chosen model supports tool calling. Only Gemini will be described as tested unless others are actually tested.

**Free-tier warning:** Google states that free-tier content is used to improve its products. The app and README will tell users not to use sensitive files with it.

**Start command (planned):** `uv run ai-data-doctor`

## 5. Data model and handling

| Record | Contents |
|---|---|
| Session | File name, SHA-256 hash, status, settings, accepted Excel risks |
| Finding | Location, problem type, evidence, explanation, risk, source (rule or agent) |
| Proposal | Operation, parameters, affected cells, decision |
| Operation | Approval, before and after values, time, active or undone |
| Trace step | Tool, arguments, result summary, duration, tokens, error |
| Memory | Preference, scope, date |

Uploaded files and the database stay in a local, git-ignored folder. The user can delete a session. Operation history contains before and after values because undo and reporting need them, so it stays local. Traces store the masked version only.

### Repair catalogue

| Operation | Default risk |
|---|---|
| Trim or collapse whitespace | Safe |
| Repair broken encoding, only when reversible | Safe |
| Standardise unambiguous dates | Safe |
| Standardise unambiguous numbers | Safe |
| Convert disguised nulls to empty | Risky |
| Merge category spellings | Risky |
| Remove exact duplicate rows | Risky |
| Standardise dates or numbers with more than one reading | Ambiguous |

True nulls, outliers, conflicting duplicate keys and unreadable values are **flag only**.

### Excel
The app checks a workbook before repair. Shapes, images, charts, tables, pivot tables, formulas, macros, external links, conditional formatting and data validation count as possible risks. If any are found, repair is blocked until the user accepts the listed risks.

Our test showed that openpyxl keeps formula text but **drops the stored results of all formulas**, including unrelated ones. They stay empty until a spreadsheet program recalculates the file. Therefore any workbook with formulas triggers the block.

### Data Quality Score
The score is calculated by the engine, never by the LLM:

`score = 100 × Σ(weight × passed checks ÷ applicable checks) ÷ Σ(weight)`

| Dimension | Weight | Measures |
|---|---|---|
| Validity | 30 | Types, dates, numbers, encoding |
| Completeness | 25 | Missing and disguised null values |
| Consistency | 25 | Whitespace, categories, mixed formats |
| Uniqueness | 20 | Duplicate rows and confirmed keys |

- Dimensions with nothing to check are shown as `N/A` and left out of both sums.
- Outliers are shown separately because an unusual value may be correct.
- The same checks and key choices are used before and after repair.
- The weights are a design choice, not an industry standard.

## 6. Evaluation harness

Metric definitions and targets are fixed in `INTENT.md`.

| Part | Plan |
|---|---|
| Generator | Seeded clean datasets, then recorded damage. At most one defect per cell, so scoring is unambiguous. |
| Development set | Used for tuning |
| Final test set | 10 files: 8 damaged and 2 clean, at least 200 defects, with subject areas and column names not used in development |
| Coverage | CSV and Excel; Turkish and English; every problem type; valid unusual values as traps |
| Comparison | Rules only against the full agent, on the same files |
| Repetition | Agent: 3 fresh runs; the worst must meet the targets. Rules only: 1 run, because it is deterministic. |
| Approval tests | Approve all, reject all and leave undecided |
| Robustness | Empty and corrupt files, single rows, LLM timeouts, invalid tool calls, instructions hidden in cells and column names |

- A run records the model, prompt version, code version, seeds, counts and tokens.
- LLM responses are not reused between the three runs.
- Interrupted runs can resume because free quotas may interrupt them. A file that cannot be completed is reported as incomplete, never dropped.
- The harness exits with an error when a target is missed or a required metric is `N/A`.
- The scorer has its own tests, including cases with zero denominators and an agent that does nothing.
- If the final test set reveals a problem that leads to tuning, that result stays published and a new test set is generated.

**Commands (planned):** `uv run python -m evals.run --mode rules` and `--mode agent`. GitHub Actions runs tests and the rules-only evaluation without an API key.

## 7. User interface

One page with a clear sequence. English, light theme, keyboard accessible, and risk is never shown by colour alone.

1. **Upload:** choose a file or a built-in sample; choose Excel sheets.
2. **Overview:** score, column profiles and possible keys.
3. **Privacy preview:** exact content to be sent; continue, use rules only or cancel.
4. **Findings:** evidence, explanation, risk and proposed repair.
5. **Review:** approve or reject, with before/after examples.
6. **Results:** score change, cell comparison, history, undo and downloads.
7. **Agent trace:** a side panel with live steps.

## 8. Security

- The server listens only on `127.0.0.1` and rejects requests from other origins.
- Uploads have size, row and unpacked-size limits. File names are never used as paths.
- LLM input passes through one privacy gate. Tool arguments are validated and no generated code is run.
- File content is delimited as data in prompts. The main protection is structural: the agent has no tool that changes data.
- File content is displayed as text, never as HTML.
- CSV cells that a spreadsheet could run as formulas are reported to the user.
- Keys are read from `.env` and never written to logs or sent to the browser.
- A secret scan runs before the first push.

## 9. Checks completed before planning (2026-12-27, Windows 11)

These were throwaway scripts in a temporary folder, not application code.

| Check | Result |
|---|---|
| Libraries on Python 3.13.18 and 3.14.11 | Passed on both |
| Detecting UTF-8, UTF-8 with BOM and Windows-1254 Turkish text | Passed |
| Uploading a Turkish CSV through FastAPI | Passed |
| Excel round trip | Formula text, leading zeros, sheets and one simple chart and table kept. Stored formula results lost. |
| Tool calling through the `openai` client | Passed against a **local fake server**, not a real LLM |
| 100,000 rows × 20 columns: read, unique and duplicate check | About 0.5 seconds |
| HyperFrames 0.10.79, Node.js 26.15.1, FFmpeg 9.1 | Rendered a 6-second H.264/AAC video |
| Video contents | Browser screenshots, a transition, Turkish captions and an audio track confirmed |

**Video decision:** use HyperFrames. An alternative is not needed. Playwright will drive the real app with installed Microsoft Edge and capture its screens; HyperFrames will add captions, transitions and music. The music will be generated by our own script to avoid licence issues. The test used placeholder screens, and its audio was quiet and needs a higher level. Node.js and FFmpeg are needed only to make the video, not to run the app.

### Failed attempts

| Problem | Finding | Response |
|---|---|---|
| Installing uv with pip on Python 3.15 hung for over 10 minutes | Its connections used IPv6 and made no progress. The exact cause was not proven. | Downloaded uv directly and verified its hash |
| First Python 3.14 install did not finish | It reached its time limit | A second attempt passed |

## 10. Folder structure (planned)

```text
ai-data-doctor/
├── src/ai_data_doctor/
│   ├── engine/      # read, profile, detect, repair, score, verify
│   ├── agent/       # loop, prompt, tools, LLM client, privacy gate
│   ├── store/       # SQLite: history, memory, traces
│   ├── web/         # API and static interface
│   └── guard.py     # approval guard
├── evals/           # generator, scorer, runner, datasets, results
├── tests/           # unit, integration, browser
├── samples/         # synthetic demo files
├── video/           # video source
├── docs/            # diagrams and screenshots
├── INTENT.md  README.md  PROGRESS.md  AGENTS.md  CLAUDE.md
└── pyproject.toml  uv.lock  .env.example  .gitignore  LICENSE
```

## 11. Development plan

Each step ends with a check that must actually pass.

| # | Step | Done when |
|---|---|---|
| 1 | Project setup and required files | App starts with one command; `.env` is ignored |
| 2 | Reading, profiling and detection | Tests pass for CSV, Excel, Turkish and damaged input |
| 3 | Repairs, guard, history, undo and score | Unapproved changes are blocked; the original's hash is unchanged |
| 4 | Generator, scorer and rules-only baseline | Scorer tests pass; baseline is recorded |
| 5 | Agent, privacy gate, memory and traces | A real LLM completes a multi-step tool task |
| 6 | User interface | A browser test covers upload to download |
| 7 | Video draft with real screens | A draft video renders |
| 8 | Tuning on the development set | Remaining errors are recorded |
| 9 | Final evaluation | Three runs are stored and summarised in the README |
| 10 | Security check and clean install | App runs from a fresh copy using only the README |
| 11 | Final video | Screens, music, captions and transitions verified |
| 12 | GitHub and delivery | All seven criteria checked one by one |

## 12. Risks

| Risk | Response |
|---|---|
| Free Gemini quota is too small. The rate-limit page did not list it for this model. | Check the limit in the user's AI Studio account before step 5; compact prompts; resumable runs |
| Multi-step tool calling through Gemini's OpenAI-compatible address behaves differently from the fake server | Test it first in step 5. The fallback is Google's own client library behind the same interface. |
| Agent adds little over rules | Publish the comparison as measured |
| Targets are missed | Publish the real result and the known weaknesses |
| Synthetic data is easier than real data | Separate subject areas for the final test; state the limit in the README |

## 13. Needed from the project owner

| Item | Needed for |
|---|---|
| Approval of this plan | Step 1 |
| A Gemini API key, entered in `.env` by the owner and never shared in chat | Step 5 |
| GitHub account, repository name and commit email | Before the first commit |

The commit email becomes public with the repository. A GitHub no-reply address avoids exposing a work address.

---

## 14. Development log

### 2026-12-27: steps 1 to 6 of the plan

**Built:** project setup, data engine, repairs, approval guard, history with undo, score, verification, report, agent,
privacy gate, memory, traces, interface, evaluation harness, tests and sample files.

**Changes from the plan**

| Change | Reason |
|---|---|
| Default model is `gemini-3.5-flash-lite` instead of `gemini-3.8-flash` | Free limits shown in the owner's AI Studio account: 500 requests a day against 20 |
| The client keeps to 15 requests a minute and 500 a day | Stops cleanly before the provider does |
| `get_profile` and `list_categories` tools removed | The first message already contains this, which saves requests |
| `confirm_hint`, `dismiss_finding` and `report_outliers` added | The agent must be able to settle unclear cases, including only part of a finding |
| `charset-normalizer` removed | See the encoding failure below |
| Samples are in the package, not in a top-level folder | They must be available in the running app |

**Problems found and solved**

| Problem | Cause | Solution |
|---|---|---|
| 175 unapproved changes reported in one evaluation file | The repaired file was correct, but its encoding was guessed again when it was read back, and a small repair changed the guess from cp1254 to cp1250. An uploaded Turkish file could have been misread in the same way. | Fixed rule instead of a guess: UTF-8, UTF-16, then Windows-1254 |
| Valid answer `None` reported as missing, 102 false findings | It was on the list of certain placeholders | It now needs judgement by the agent or user |
| `Decor` not matched with `Décor` | Only Turkish accents were ignored | All accents are ignored when comparing |
| One odd value changed the thousands style of a whole column | Too little evidence was accepted | At least three values are needed |
| Missing line break at the end of a file was added | The writer always ends with one | The original ending is kept |

**Rules-only baseline on the development set** (4 files, 167 defects; used for tuning, not a final result)

| Run | Recall | Precision | Correct repairs | Preserved | Unapproved |
|---|---|---|---|---|---|
| First | 83.2% | 57.7% | 87.5% | 96.2% | 175 |
| After the fixes | 85.0% | 100% | 100% | 100% | 0 |

The rules found 0 of 19 category values that need understanding. The final set has not been scored in any mode.

**Known weakness of the final set:** it uses other subjects and column names, but the same author wrote the rules and the
generator, and both sets are damaged by the same functions. It is not independent real-world data.

**Checks run on Windows 11**

| Check | Result |
|---|---|
| Unit, integration and scorer tests | 125 passed |
| Browser tests with Microsoft Edge, upload to download | 5 passed |
| Clean copy started with `uv run ai-data-doctor`, sample opened | Passed; ready in 23 seconds with packages already in the uv cache |
| Agent | At this point tested against a local fake LLM server only |
| Linux and GitHub Actions | Not run yet |

### 2026-12-27 and 28: real model, failed final evaluation and rework

**Real model check.** `gemini-3.5-flash-lite` passed tool calling, a multi-step conversation with tool results, and
structured output on the free tier.

**Tuning on the development set**

| Version | Recall | Precision | What was learned |
|---|---|---|---|
| 1. General tools | 91.0% | 59.8% | The model said "`None` is valid" but called `confirm_hint`, which means the opposite. It skipped category columns. |
| 2. `is_a_problem`, `not_a_problem` and one required review per category column | One file incomplete | - | Values already handled by a rule caused an error loop |
| 3. Handled values are skipped | 100%, 100% | 60.9%, 79.1% | The model had no way to report only part of a finding |
| 4. Conditional decisions, checked against the data | 99.4%, 97.0% | 100%, 99.4% | Real gaps could be dismissed together with explained ones |
| 5. The same check for dismissals | 99.4% | 100% | Code frozen in commit `bed9d76` |

**First final evaluation: failed.** Run 1 of 3 missed the precision target: 30.8% in `loans_tr`, 59.8% in `repairs_en`
and 0% in `clean_loans_tr`. Every run must meet all targets, so the evaluation could no longer pass. Runs 2 and 3 were
stopped to save the daily quota. The output and all ten traces of run 1 are kept in
`evals/results/first_final_agent_failed/`. No totals exist, because the runner only stored them after the last run.

| Cause | Change |
|---|---|
| The agent saw that a status explained the empty cells but finished without deciding | `finish` asks once about such gaps |
| A condition was accepted although most of its rows were empty too | Such a condition is refused |
| The agent wrote that Cash means Nakit but merged it into Havale | The meaning is written before the target is chosen |

**Decisions to keep the evaluation reliable** (agreed with the project owner on 2026-12-28)

| Decision | Reason |
|---|---|
| The first final set is now the regression test `first_final` | Its results were used for changes, so it is no longer unseen |
| A new final set has other subjects, columns and seeds, 446 defects against 448 | An unseen set is needed for the published result |
| The new set is harder: it has rare but correct values close to a frequent one, such as Pony and Horse | It tests that the agent does not merge everything that is similar |
| A final set is not changed after the first scoring, and the runner refuses to replace a published final agent result | Test data must not be fitted to the agent |
| The agent may answer "cannot decide" or list values as unsure. The user sees them without a repair | No forced repairs. Undecided cells count as not found, so this lowers recall and cannot improve it |
| A merge needs an exact relation, matching numbers, plausible spelling for typing mistakes and a clearly rarer value | Similar meaning alone is not enough |
| Targets stay as approved in `INTENT.md` | |
| Results are stored after each run, and a failed run ends the evaluation | An interrupted evaluation leaves its results, and no quota is wasted |

**Limit of independence:** the same author wrote the rules, the generator and both final sets.

**Merge caution, first attempt:** with a free "unsure" list the agent also listed clear cases ("ANK is short for Ankara"),
and recall on the development set fell to 92.8%. An unsure value now needs at least two possible meanings.

**Regression test on set 1:** all targets met in one run: recall 96.2%, precision 100%, no false findings in clean files.

**Second evaluation on unseen files: failed** (code frozen in `9f73d44`). Run 1 met all targets with recall 93.5% and
precision 100%. Run 2 had recall 95.3% but precision 60.6%, so the evaluation stopped. Both runs, with all 20 traces,
are kept in `evals/results/second_final_agent_failed/`.

| Cause | Change |
|---|---|
| In two clean files the agent wrote "None is a legitimate value rather than a missing value" and then called `is_a_problem`. The same question was asked in two tools with similar names. | The placeholder list of `review_categories` now settles this question. The second tool refuses it and points there. |

**Third set** (written before the change was measured, code frozen in `d597736`): other subjects, columns and seeds, the
same structure and the same kinds of traps. Decisions agreed with the project owner on 2026-12-28:
- The scenarios and difficulty of the third set are not changed.
- It is measured once, with three runs, and the result is published whatever it is.
- No further improvement round follows. Delivery has priority: video, security check, documents and GitHub.

**After the change, one run each, on files that are no longer unseen:** development set recall 98.8% and precision 100%;
set 2 recall 95.7% and precision 100%, with no false findings in clean files.

**Known gaps, not fixed because delivery has priority:** some repeated identifiers, and mixed number formats in a column
without a clear main format (`gym_en`, column `paid`).

**Quota on 2026-12-27, Pacific time** (limit 500): 386 requests were used after the second evaluation. The rest is
enough for the video and one regression run, but not for three runs of set 3 (about 155 requests). Set 3 therefore waits
for the next quota day, which starts at 11:00 in Türkiye.

**Published on 2026-12-28.** All Git objects were scanned before the push: no key, no company data, no personal data.
`pip-audit` found no known vulnerability. A copy cloned from GitHub started with the README command.

| Problem | Cause | Solution |
|---|---|---|
| First GitHub Actions run failed on Windows | The evaluation command could not print `≥` in a console without UTF-8. The development computer had UTF-8 switched on, which hid it. | The command writes UTF-8 itself; a test covers it. Scoring is unchanged. |
| The first start of a cloned copy took more than 40 seconds, a later one 21 | Packages are installed and compiled at the first start | Noted in the README |

**Commit address corrected on 2026-12-28.** The first seven commits used an address with a missing digit, so GitHub linked
them to an unrelated account. The project owner approved a rewrite of the history. Only the author and committer address
changed; files, dates and messages are identical. Commit numbers in this file are the new ones.

**Third evaluation on unseen files: all targets met in three of three runs** (2026-12-28, code version `b0b9f9bf0b1e`,
unchanged since the freeze). It used 123 requests of the new daily quota.

| Metric | Target | Run 1 | Run 2 | Run 3 |
|---|---|---|---|---|
| Recall | ≥ 85% | 95.4% (412/432) | 93.3% (403/432) | 94.2% (407/432) |
| Precision | ≥ 90% | 100% | 100% | 100% |
| Correct repairs | ≥ 95% | 100% (278/278) | 100% (275/275) | 100% (279/279) |

- Rules only on the same files: recall 82.9%, so the target is missed without the agent.
- Weakest file: `parcels_en`, recall 82.1% in run 3. The targets apply to a whole run, not to each file.
- Missed: 8 of 16 repeated identifiers in every run, errors in a price column with two number formats, 8 empty cells in
  `choir_tr` in runs 2 and 3, and some short forms or translations.
- The computer was unreliable, so a local helper, not part of the repository, called the same evaluation code and stored each
  finished file, to continue after a shutdown. No interruption happened: the runs are complete and nothing was repeated.
- As agreed, nothing was tuned afterwards.

### Remaining work
None in the product. The project owner submits the delivery form.
