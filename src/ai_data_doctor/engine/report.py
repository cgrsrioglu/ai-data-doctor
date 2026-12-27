"""Quality and change report as JSON and as a self-contained HTML page."""

from collections import Counter
from html import escape
from typing import Any

from .models import Risk
from .repairs import CATALOGUE

MODES = {
    "rules": "Rules only. No AI was used.",
    "agent": "Rules and AI review.",
    "rules_fallback": "Rules only. The AI review did not finish and its results were discarded.",
    "none": "Not analysed.",
}


def build(session: Any, check: dict, changes: list[dict]) -> dict:
    def name(sheet: str, column: int | None) -> str | None:
        return session.columns[sheet][column].name if column is not None else None

    return {
        "file": session.name,
        "original_sha256": session.file_hash,
        "analysis": MODES[session.mode],
        "ai": {k: v for k, v in session.agent.items() if k in ("status", "models", "summary", "prompt_version")},
        "score_before": session.score_before,
        "score_after": session.score_after,
        "verification": check,
        "accepted_excel_risks": session.dataset.risks if session.accepted_risks else [],
        "file_notes": session.dataset.info.get("notes", []),
        "findings": [
            {
                "sheet": f.sheet,
                "column": name(f.sheet, f.column),
                "problem": f.problem,
                "count": len(f.cells),
                "explanation": f.explanation,
                "found_by": f.source,
                "status": "dismissed" if f.dismissed_reason else "needs judgement" if f.hint else "found",
                "dismissed_reason": f.dismissed_reason,
            }
            for f in session.findings
        ],
        "operations": [
            {
                "id": o.id,
                "repair": CATALOGUE[o.operation][2],
                "sheet": o.sheet,
                "column": name(o.sheet, o.column),
                "changes": len(o.changes),
                "risk": o.risk,
                "approval": o.approval,
                "approved_at": o.approved_at,
                "status": "active" if o.active else f"undone at {o.undone_at}",
            }
            for o in session.operations
        ],
        "undecided_repairs": sum(p.status == "pending" for p in session.proposals),
        "changes_shown": changes,
    }


def _table(head: list[str], rows: list[list[Any]]) -> str:
    if not rows:
        return "<p>None.</p>"
    cells = "".join(f"<th>{escape(h)}</th>" for h in head)
    body = "".join(
        "<tr>" + "".join(f"<td>{escape(str(v if v is not None else ''))}</td>" for v in r) + "</tr>" for r in rows
    )
    return f"<table><thead><tr>{cells}</tr></thead><tbody>{body}</tbody></table>"


def html(report: dict) -> str:
    check = report["verification"]
    before, after = report["score_before"], report["score_after"]
    status = Counter(f["status"] for f in report["findings"])
    safe = sum(o["risk"] == Risk.SAFE for o in report["operations"])
    dimensions = [
        [n.title(), d["weight"], _score(d["score"]), _score(after["dimensions"][n]["score"])]
        for n, d in before["dimensions"].items()
    ]
    findings = [
        [
            f["problem"].replace("_", " "),
            f["column"],
            f["count"],
            f["dismissed_reason"] or f["explanation"],
            f["found_by"],
            f["status"],
        ]
        for f in report["findings"]
    ]
    operations = [
        [o["repair"], o["column"], o["changes"], o["risk"], o["approval"], o["approved_at"], o["status"]]
        for o in report["operations"]
    ]
    changes = [[c["row"], c["column"] or "(row removed)", c["before"], c["after"]] for c in report["changes_shown"]]
    notes = "".join(f"<li>{escape(n)}</li>" for n in [*report["file_notes"], *report["accepted_excel_risks"]])
    summary = report["ai"].get("summary")
    verdict = "Passed" if check["passed"] else "Failed: " + " ".join(check["problems"])
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><title>Data quality report</title><style>
body{{font:15px/1.55 system-ui,sans-serif;color:#1b2430;max-width:1000px;margin:40px auto;padding:0 20px}}
h1{{margin-bottom:4px}}h2{{margin-top:36px;font-size:19px}}table{{border-collapse:collapse;width:100%;font-size:14px}}
th,td{{text-align:left;padding:7px 9px;border-bottom:1px solid #dde3ea;vertical-align:top;overflow-wrap:anywhere}}
th{{background:#f4f6f8}}.score{{font-size:26px;font-weight:650}}
</style></head><body><h1>Data quality report</h1><p>{escape(report["file"])}</p>
<p class="score">Score {_score(before["score"])} → {_score(after["score"])}</p>
<p>{escape(report["analysis"])}</p>{f"<p>{escape(summary)}</p>" if summary else ""}
<p>Check of the repaired file: <strong>{escape(verdict)}</strong>. {check["changed_cells"]} cells changed,
{check["removed_rows"]} rows removed, {check["unapproved_changes"]} unapproved changes.
Original file unchanged: {"yes" if check["original_unchanged"] else "no"}.</p>
{f"<h2>Notes and accepted risks</h2><ul>{notes}</ul>" if notes else ""}
<h2>Score by dimension</h2>{_table(["Dimension", "Weight", "Before", "After"], dimensions)}
<h2>Findings ({status["found"]} found, {status["dismissed"]} dismissed)</h2>
{_table(["Problem", "Column", "Count", "Explanation", "Found by", "Status"], findings)}
<h2>Repairs ({len(operations)}, of which {safe} safe)</h2>
{_table(["Repair", "Column", "Changes", "Risk", "Approval", "Time", "Status"], operations)}
<h2>Changes</h2><p>Up to 1,000 changes are listed.</p>{_table(["Row", "Column", "Before", "After"], changes)}
<p>Original SHA-256: <code>{report["original_sha256"]}</code></p></body></html>"""


def _score(value: float | None) -> str:
    return "N/A" if value is None else f"{value:g}"
