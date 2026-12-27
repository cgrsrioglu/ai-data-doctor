"""HTTP API and static interface. It listens on this computer only."""

from pathlib import Path
from typing import Any
from urllib.parse import quote, urlsplit

from fastapi import FastAPI, HTTPException, Request, Response, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from ..agent.llm import LLMUnavailable
from ..agent.runner import Agent
from ..config import Settings
from ..engine import report
from ..engine.models import Risk
from ..engine.repairs import CATALOGUE, RepairError
from ..engine.table import MAX_BYTES, FileError
from ..guard import ApprovalError
from ..service import Service, Session, SessionError

STATIC = Path(__file__).parent / "static"
SAMPLES = Path(__file__).parent.parent / "samples"
LOCAL = {"127.0.0.1", "localhost", "testserver"}


class AnalyzeBody(BaseModel):
    sheets: list[str] | None = None


class PreviewBody(BaseModel):
    withheld: dict[str, list[int]] = Field(default_factory=dict)


class StartBody(PreviewBody):
    digest: str


class DecisionBody(BaseModel):
    fingerprint: str | None = None  # None rejects the repair
    remember: bool = False


class GroupBody(BaseModel):
    approvals: dict[str, str]  # proposal id: fingerprint


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings()
    service = Service(settings.app_data_dir)
    agent = Agent(service, settings)
    app = FastAPI(title="AI Data Doctor", docs_url=None, redoc_url=None, openapi_url=None)
    app.state.service, app.state.agent = service, agent

    @app.middleware("http")
    async def protect(request: Request, call_next):
        # Other websites open in the same browser must not be able to use this app.
        host = urlsplit(f"//{request.headers.get('host', '')}").hostname
        origin = request.headers.get("origin")
        if host not in LOCAL or (origin and urlsplit(origin).netloc != request.headers.get("host")):
            return JSONResponse({"detail": "This request did not come from the app."}, 403)
        if int(request.headers.get("content-length") or 0) > MAX_BYTES + 100_000:
            return JSONResponse({"detail": "This file is larger than 25 MB."}, 413)
        response = await call_next(request)
        response.headers["Content-Security-Policy"] = (
            "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' data:; "
            "connect-src 'self'; font-src 'self'; form-action 'none'; base-uri 'none'; frame-ancestors 'none'"
        )
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        if request.url.path.startswith("/api"):
            response.headers["Cache-Control"] = "no-store"
        return response

    def fail(status: int):
        async def handler(_: Request, error: Exception) -> JSONResponse:
            return JSONResponse({"detail": str(error)}, status)

        return handler

    for kind, status in {
        FileError: 422, SessionError: 409, ApprovalError: 403, RepairError: 422, LLMUnavailable: 503,
    }.items():  # fmt: skip
        app.add_exception_handler(kind, fail(status))

    def find(session_id: str) -> Session:
        try:
            return service.get(session_id)
        except KeyError:
            raise HTTPException(404, "This session does not exist any more.") from None

    @app.get("/api/config")
    def config() -> dict:
        samples = [{"id": p.name, "name": p.stem.replace("_", " ")} for p in sorted(SAMPLES.glob("*.*"))]
        return {
            "agent_available": settings.agent_available,
            "model": settings.llm_model if settings.agent_available else None,
            "provider": urlsplit(settings.llm_base_url).hostname if settings.agent_available else None,
            "samples": samples,
        }

    @app.post("/api/upload")
    def upload(file: UploadFile) -> dict:
        return view(service.create(file.filename or "file", file.file.read(MAX_BYTES + 1)))

    @app.post("/api/samples/{name}")
    def sample(name: str) -> dict:
        path = next((p for p in SAMPLES.glob("*.*") if p.name == name), None)
        if path is None:
            raise HTTPException(404, "This sample does not exist.")
        return view(service.create(path.name, path.read_bytes()))

    @app.get("/api/sessions")
    def sessions() -> list[dict]:
        return service.store.list_sessions()

    @app.get("/api/sessions/{session_id}")
    def session_view(session_id: str) -> dict:
        return view(find(session_id))

    @app.delete("/api/sessions/{session_id}")
    def remove(session_id: str) -> dict:
        find(session_id)
        service.delete(session_id)
        return {"deleted": session_id}

    @app.post("/api/sessions/{session_id}/analyze")
    def analyze(session_id: str, body: AnalyzeBody) -> dict:
        session = find(session_id)
        service.analyze(session, body.sheets)
        return view(session)

    @app.post("/api/sessions/{session_id}/agent/preview")
    def agent_preview(session_id: str, body: PreviewBody) -> dict:
        return agent.preview(find(session_id), body.withheld)

    @app.post("/api/sessions/{session_id}/agent")
    def agent_start(session_id: str, body: StartBody) -> dict:
        session = find(session_id)
        agent.start(session, body.digest, body.withheld)
        return view(session)

    @app.delete("/api/sessions/{session_id}/agent")
    def agent_cancel(session_id: str) -> dict:
        agent.cancel(find(session_id))
        return {"status": "cancelling"}

    @app.get("/api/sessions/{session_id}/trace")
    def trace(session_id: str) -> dict:
        session = find(session_id)
        return {"agent": session.agent, "steps": service.store.traces(session_id)}

    @app.post("/api/sessions/{session_id}/accept-risks")
    def accept_risks(session_id: str) -> dict:
        session = find(session_id)
        service.accept_risks(session)
        return view(session)

    @app.post("/api/sessions/{session_id}/proposals/{proposal_id}")
    def decide(session_id: str, proposal_id: str, body: DecisionBody) -> dict:
        session = find(session_id)
        service.decide(session, proposal_id, body.fingerprint, individual=True, remember=body.remember)
        return view(session)

    @app.post("/api/sessions/{session_id}/approve-safe")
    def approve_safe(session_id: str, body: GroupBody) -> dict:
        session = find(session_id)
        skipped = []
        for proposal_id, mark in body.approvals.items():
            try:
                service.decide(session, proposal_id, mark, individual=False)
            except ApprovalError as error:
                skipped.append({"id": proposal_id, "reason": str(error)})
        return view(session) | {"skipped": skipped}

    @app.post("/api/sessions/{session_id}/operations/{operation_id}/undo")
    def undo(session_id: str, operation_id: str) -> dict:
        session = find(session_id)
        reopened = service.undo(session, operation_id)
        return view(session) | {"reopened": reopened}

    @app.get("/api/sessions/{session_id}/results")
    def results(session_id: str) -> dict:
        session = find(session_id)
        _, check = service.export(session)
        return {"verification": check, "changes": service.comparison(session)}

    @app.get("/api/sessions/{session_id}/download/{kind}")
    def download(session_id: str, kind: str) -> Response:
        session = find(session_id)
        data, check = service.export(session)
        stem, suffix = Path(session.name).stem, session.dataset.kind
        if kind == "file":
            if not check["passed"]:
                raise HTTPException(500, "The repaired file did not pass its check, so it is not offered.")
            media = "text/csv" if suffix == "csv" else "application/octet-stream"
            return attachment(data, f"{stem}_repaired.{suffix}", media)
        body = report.build(session, check, service.comparison(session, 1000))
        if kind == "report.html":
            return attachment(report.html(body).encode(), f"{stem}_report.html", "text/html")
        if kind == "report.json":
            return attachment(JSONResponse(body).body, f"{stem}_report.json", "application/json")
        raise HTTPException(404, "Unknown download.")

    @app.get("/api/memory")
    def memory() -> list[dict]:
        return service.store.memories()

    @app.delete("/api/memory")
    def forget_all() -> list[dict]:
        service.store.forget()
        return []

    @app.delete("/api/memory/{memory_id}")
    def forget(memory_id: int) -> list[dict]:
        service.store.forget(memory_id)
        return service.store.memories()

    @app.get("/", response_class=HTMLResponse)
    def index() -> FileResponse:
        return FileResponse(STATIC / "index.html")

    app.mount("/static", StaticFiles(directory=STATIC), name="static")
    return app


def attachment(data: bytes, name: str, media: str) -> Response:
    return Response(
        data, media_type=media, headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(name)}"}
    )


def view(session: Session) -> dict[str, Any]:
    """Session state for the interface. Large lists are shortened; counts stay exact."""
    with session.lock:
        tables = session.dataset.tables

        def cell(sheet: str, row: int) -> int:
            return row + tables[sheet].first_row

        def shown(value: Any) -> str:
            if isinstance(value, list):
                return " | ".join(map(str, value))
            return "" if value is None else str(value)

        sheets = [{"name": n, "rows": len(t.df), "columns": len(t.columns)} for n, t in tables.items()]
        columns = [
            {
                "sheet": s, "index": c.index, "name": c.name, "kind": c.kind, "missing": c.missing, "rows": c.rows,
                "distinct": c.distinct, "key": c.key, "optional": c.optional, "patterns": c.patterns[:4],
                "stats": {k: v for k, v in c.stats.items() if k in ("min", "median", "max")},
            }
            for s in session.sheets for c in session.columns[s]
        ]  # fmt: skip
        findings = [
            {
                "id": f.id, "sheet": f.sheet, "problem": f.problem, "count": len(f.cells), "source": f.source,
                "column": session.columns[f.sheet][f.column].name if f.column is not None else None,
                "explanation": f.explanation, "hint": f.hint, "dismissed": f.dismissed_reason,
                "examples": [
                    {"row": cell(f.sheet, r), "value": shown(tables[f.sheet].df[c][r]) if c >= 0 else None}
                    for r, c in f.cells[:4]
                ],
            }
            for f in session.findings
        ]  # fmt: skip
        proposals = [
            {
                "id": p.id, "finding": p.finding_id, "risk": p.risk, "status": p.status, "source": p.source,
                "title": CATALOGUE[p.operation][2], "reason": p.reason,
                "can_remember": p.operation in ("merge_categories", "nulls_to_empty"),
                "options": [
                    {
                        "label": o.label, "fingerprint": o.fingerprint, "count": len(o.changes),
                        "suggested": o.suggested and p.risk == Risk.AMBIGUOUS,
                        "examples": _examples(o.changes, lambda r, s=p.sheet: cell(s, r), shown),
                    }
                    for o in p.options
                ],
            }
            for p in session.proposals
        ]  # fmt: skip
        operations = [
            {
                "id": o.id, "title": CATALOGUE[o.operation][2], "count": len(o.changes), "active": o.active,
                "column": session.columns[o.sheet][o.column].name if o.column is not None else None,
                "approval": o.approval, "at": o.approved_at, "undone_at": o.undone_at, "risk": o.risk,
            }
            for o in session.operations
        ]  # fmt: skip
        return {
            "id": session.id, "name": session.name, "kind": session.dataset.kind, "mode": session.mode,
            "notes": session.dataset.info.get("notes", []), "risks": session.dataset.risks,
            "accepted_risks": session.accepted_risks, "sheets": sheets, "analysed": session.sheets,
            "columns": columns, "findings": findings, "proposals": proposals, "operations": operations,
            "agent": session.agent, "score_before": session.score_before, "score_after": session.score_after,
        }  # fmt: skip


def _examples(changes: list, place: Any, shown: Any) -> list[dict]:
    """A few changes with different values, which say more than the first rows would."""
    out, seen = [], set()
    for change in changes:
        key = (str(change.before), str(change.after))
        if key not in seen:
            seen.add(key)
            row = {"row": place(change.row), "before": shown(change.before), "removed": change.column is None}
            out.append(row | {"after": shown(change.after)})
        if len(out) == 5:
            break
    return out
