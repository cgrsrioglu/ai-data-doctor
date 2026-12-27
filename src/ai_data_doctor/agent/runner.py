"""The agent loop: investigate, judge and propose. It ends with a summary or falls back to the rules."""

import time
from collections import Counter
from threading import Event, Thread

from ..config import Settings
from ..service import Service, Session, SessionError
from .llm import Cancelled, LLMClient, LLMUnavailable
from .privacy import PrivacyGate, digest
from .prompt import PROMPT_VERSION, SYSTEM_PROMPT
from .tools import ToolBox, tool_schemas

MAX_STEPS = 10  # LLM requests per sheet
MAX_CALLS = 40  # tool calls per sheet
MAX_TOKENS = 150_000  # input and output per sheet


class AgentStopped(RuntimeError):
    """The agent broke a limit or never finished."""


class Agent:
    def __init__(self, service: Service, settings: Settings):
        self.service, self.settings = service, settings
        self._cancel: dict[str, Event] = {}

    def preview(self, session: Session, withheld: dict[str, list[int]] | None = None) -> dict:
        """Exactly what the first request for each sheet will contain."""
        if session.mode == "none":
            raise SessionError("Analyse the file first.")
        gates = self._gates(session, withheld)
        messages = [g.first_message() for g in gates]
        return {
            "messages": [{"sheet": g.sheet, "content": m} for g, m in zip(gates, messages, strict=True)],
            "digest": digest(messages),
            "shared_columns": [
                {"sheet": s, "index": c.index, "name": c.name, "values": c.distinct}
                for s in session.sheets
                for c in session.columns[s]
                if c.kind == "category"
            ],
        }

    def _gates(self, session: Session, withheld: dict[str, list[int]] | None) -> list[PrivacyGate]:
        return [PrivacyGate(session, s, set((withheld or {}).get(s, []))) for s in session.sheets]

    def start(self, session: Session, shown_digest: str, withheld: dict | None = None, wait: bool = False) -> None:
        """Begin the review. `shown_digest` proves that the user saw the content that will be sent."""
        with session.lock:
            if session.mode not in ("rules", "rules_fallback") or session.agent["status"] == "running":
                raise SessionError("The AI review has already run for this file.")
            if session.operations:
                raise SessionError("Start the AI review before applying repairs.")
            if self.preview(session, withheld)["digest"] != shown_digest:
                raise SessionError("The information to be sent has changed. Please check the preview again.")
            client = LLMClient(self.settings, self.service.store)
            session.agent = {"status": "running", "prompt_version": PROMPT_VERSION}
        cancel = self._cancel[session.id] = Event()
        if wait:
            self._run(session, client, withheld, cancel)
        else:
            Thread(target=self._run, args=(session, client, withheld, cancel), daemon=True).start()

    def cancel(self, session: Session) -> None:
        if event := self._cancel.get(session.id):
            event.set()

    def _run(self, session: Session, client: LLMClient, withheld: dict | None, cancel: Event) -> None:
        snapshot = (
            [f.model_copy(deep=True) for f in session.findings],
            [p.model_copy(deep=True) for p in session.proposals],
        )
        usage = Counter()
        models: set[str] = set()
        summaries, status, message, kind = [], "done", "", None
        try:
            for gate in self._gates(session, withheld):
                summaries.append(self._review(session, gate, client, cancel, usage, models))
        except Cancelled:
            status, kind, message = "cancelled", "cancelled", "You cancelled the AI review."
        except (LLMUnavailable, AgentStopped) as error:
            status, message = "failed", str(error)
            kind = error.kind if isinstance(error, LLMUnavailable) else "stopped"
        except Exception as error:  # A bug here must not leave the session running for ever.
            status, kind, message = "failed", "internal", "The AI review stopped because of an internal error."
            self.service.store.add_trace(session.id, {"kind": "error", "text": f"{type(error).__name__}"})
        with session.lock:
            if status == "done":
                session.mode = "agent"
            else:
                # A half-finished review is not mixed into the results.
                session.findings, session.proposals = snapshot
                session.mode = "rules_fallback"
                self.service.store.add_trace(
                    session.id, {"kind": "error", "text": f"{message} Results come from the rules only."}
                )
            session.agent = {
                "status": status,
                "message": message,
                "error_kind": kind,
                "summary": " ".join(summaries),
                "prompt_version": PROMPT_VERSION,
                "models": sorted(models),
                **{k: usage[k] for k in ("requests", "tool_calls", "input_tokens", "output_tokens")},
            }
            self.service.save(session)
        self._cancel.pop(session.id, None)

    def _review(
        self, session: Session, gate: PrivacyGate, client: LLMClient, cancel: Event, usage: Counter, models: set[str]
    ) -> str:
        store, tools, box = self.service.store, tool_schemas(), ToolBox(self.service, session, gate)

        def notify(text: str) -> None:
            store.add_trace(session.id, {"kind": "notice", "text": text})

        first = gate.first_message()
        messages: list[dict] = [{"role": "system", "content": SYSTEM_PROMPT}, {"role": "user", "content": first}]
        store.add_trace(session.id, {"kind": "sent", "text": f'Profile of "{gate.sheet}" sent.', "content": first})
        seen: Counter = Counter()
        calls = tokens = 0
        for _ in range(MAX_STEPS):
            reply, details = client.complete(messages, tools, cancel, notify)
            models.add(details["model"])
            used = (details["input_tokens"] or 0) + (details["output_tokens"] or 0)
            tokens += used
            usage.update(requests=1, input_tokens=details["input_tokens"] or 0)
            usage.update(output_tokens=details["output_tokens"] or 0)
            store.add_trace(session.id, {"kind": "llm", "text": reply.content or "", **details})
            # The reply is returned complete, because some providers attach data they need back.
            messages.append(reply.model_dump(exclude_none=True))
            if not reply.tool_calls:
                messages.append({"role": "user", "content": "Use the tools. Call finish when the review is complete."})
                continue
            for call in reply.tool_calls:
                calls += 1
                usage.update(tool_calls=1)
                if calls > MAX_CALLS:
                    raise AgentStopped("The AI review used too many steps and was stopped.")
                name, raw = call.function.name, call.function.arguments
                started = time.monotonic()
                seen[(name, raw)] += 1
                if seen[(name, raw)] > 2:
                    args, result, worked = {}, '{"error":"This exact call was already made. Use its result."}', False
                else:
                    args, result, worked = box.call(name, raw)
                store.add_trace(
                    session.id,
                    {
                        "kind": "tool",
                        "tool": name,
                        "args": args,
                        "result": result,
                        "ok": worked,
                        "ms": round((time.monotonic() - started) * 1000),
                    },
                )
                messages.append({"role": "tool", "tool_call_id": call.id, "content": result})
            if box.finished is not None:
                return box.finished
            if tokens > MAX_TOKENS:
                raise AgentStopped("The AI review used too many tokens and was stopped.")
        raise AgentStopped("The AI review did not finish within its step limit.")
