"""Local SQLite storage: sessions, operation history, agent traces and memory."""

import json
import sqlite3
import threading
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

_SCHEMA = """
CREATE TABLE IF NOT EXISTS sessions (id TEXT PRIMARY KEY, name TEXT, created TEXT, state TEXT);
CREATE TABLE IF NOT EXISTS operations (session TEXT, id TEXT, body TEXT, PRIMARY KEY (session, id));
CREATE TABLE IF NOT EXISTS traces (session TEXT, step INTEGER, body TEXT, PRIMARY KEY (session, step));
CREATE TABLE IF NOT EXISTS memory (
    id INTEGER PRIMARY KEY, kind TEXT, column_name TEXT, body TEXT, created TEXT,
    UNIQUE (kind, column_name, body)
);
CREATE TABLE IF NOT EXISTS llm_requests (day TEXT, model TEXT, count INTEGER, PRIMARY KEY (day, model));
"""


def now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def _dump(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, default=str)


class Store:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self._db = sqlite3.connect(path, check_same_thread=False, isolation_level=None)
        self._db.executescript("PRAGMA journal_mode=WAL; PRAGMA secure_delete=ON;" + _SCHEMA)
        self._lock = threading.Lock()

    def close(self) -> None:
        self._db.close()

    def _run(self, sql: str, *args: Any) -> list[tuple]:
        with self._lock:
            return self._db.execute(sql, args).fetchall()

    # sessions
    def save_session(self, session_id: str, name: str, state: dict) -> None:
        self._run(
            "INSERT INTO sessions VALUES (?,?,?,?) ON CONFLICT(id) DO UPDATE SET state=excluded.state",
            session_id, name, now(), _dump(state),
        )  # fmt: skip

    def load_session(self, session_id: str) -> dict | None:
        rows = self._run("SELECT state FROM sessions WHERE id=?", session_id)
        return json.loads(rows[0][0]) if rows else None

    def list_sessions(self) -> list[dict]:
        rows = self._run("SELECT id, name, created FROM sessions ORDER BY created DESC LIMIT 20")
        return [dict(zip(("id", "name", "created"), row, strict=True)) for row in rows]

    def delete_session(self, session_id: str) -> None:
        with self._lock:
            for table, key in (("sessions", "id"), ("operations", "session"), ("traces", "session")):
                self._db.execute(f"DELETE FROM {table} WHERE {key}=?", (session_id,))  # noqa: S608 - fixed names

    # operation history
    def save_operation(self, session_id: str, operation: dict) -> None:
        self._run("INSERT OR REPLACE INTO operations VALUES (?,?,?)", session_id, operation["id"], _dump(operation))

    def operations(self, session_id: str) -> list[dict]:
        rows = self._run("SELECT body FROM operations WHERE session=? ORDER BY rowid", session_id)
        return sorted((json.loads(r[0]) for r in rows), key=lambda o: int(o["id"][1:]))

    # traces
    def add_trace(self, session_id: str, body: dict) -> None:
        with self._lock:
            step = self._db.execute("SELECT COUNT(*) FROM traces WHERE session=?", (session_id,)).fetchone()[0]
            self._db.execute("INSERT INTO traces VALUES (?,?,?)", (session_id, step, _dump({"at": now()} | body)))

    def traces(self, session_id: str) -> list[dict]:
        return [
            json.loads(r[0]) for r in self._run("SELECT body FROM traces WHERE session=? ORDER BY step", session_id)
        ]

    # memory
    def remember(self, kind: str, column_name: str, body: dict) -> None:
        self._run(
            "INSERT OR IGNORE INTO memory (kind, column_name, body, created) VALUES (?,?,?,?)",
            kind, column_name.casefold(), json.dumps(body, ensure_ascii=False, sort_keys=True), now(),
        )  # fmt: skip

    def memories(self, column_name: str | None = None) -> list[dict]:
        sql, args = "SELECT id, kind, column_name, body, created FROM memory", ()
        if column_name is not None:
            sql, args = sql + " WHERE column_name=?", (column_name.casefold(),)
        return [
            {"id": i, "kind": k, "column": c, "body": json.loads(b), "created": d}
            for i, k, c, b, d in self._run(sql + " ORDER BY id DESC", *args)
        ]

    def forget(self, memory_id: int | None = None) -> None:
        if memory_id is None:
            self._run("DELETE FROM memory")
        else:
            self._run("DELETE FROM memory WHERE id=?", memory_id)

    # local request counter, so the app can stop before a daily quota is used up
    def count_request(self, day: str, model: str) -> int:
        self._run(
            "INSERT INTO llm_requests VALUES (?,?,1) ON CONFLICT(day, model) DO UPDATE SET count=count+1",
            day,
            model,
        )
        return self.requests_on(day, model)

    def requests_on(self, day: str, model: str) -> int:
        rows = self._run("SELECT count FROM llm_requests WHERE day=? AND model=?", day, model)
        return rows[0][0] if rows else 0
