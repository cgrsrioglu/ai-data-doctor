import json
import threading
from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from ai_data_doctor.agent.llm import LLMClient
from ai_data_doctor.config import Settings
from ai_data_doctor.service import Service


def make_csv(rows: list[str], header: str = "id;city;amount;day") -> bytes:
    return "\n".join([header, *rows]).encode("utf-8")


def orders(count: int = 60, **changes: str) -> bytes:
    """Clean rows, with single rows replaced: orders(r5="...")."""
    cities = ["İstanbul", "Ankara", "İzmir"]
    rows = [f"S{i:03d};{cities[i % 3]};{100 + i},50;{i % 28 + 1:02d}.04.2026" for i in range(count)]
    for key, line in changes.items():
        rows[int(key[1:])] = line
    return make_csv(rows)


@pytest.fixture
def service(tmp_path):
    service = Service(tmp_path / "data")
    yield service
    service.store.close()


@pytest.fixture
def session(service):
    def make(data: bytes, name: str = "file.csv"):
        session = service.create(name, data)
        service.analyze(session)
        return session

    return make


class FakeLLM:
    """A local server that speaks the provider's protocol and plays back scripted answers."""

    def __init__(self):
        self.script: deque = deque()
        self.requests: list[dict] = []
        fake = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["content-length"])))
                fake.requests.append(body)
                status, headers, answer = fake.script.popleft() if fake.script else (500, {}, {"error": "no script"})
                data = json.dumps(answer).encode()
                self.send_response(status)
                for key, value in {"content-type": "application/json", "content-length": len(data), **headers}.items():
                    self.send_header(key, str(value))
                self.end_headers()
                self.wfile.write(data)

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{self.server.server_port}/v1"

    def calls(self, *calls: tuple[str, dict]) -> None:
        tool_calls = [
            {
                "id": f"c{len(self.script)}_{i}",
                "type": "function",
                "function": {"name": name, "arguments": json.dumps(args)},
                "extra_content": {"google": {"thought_signature": "keep-me"}},
            }
            for i, (name, args) in enumerate(calls)
        ]
        self.message({"role": "assistant", "content": None, "tool_calls": tool_calls})

    def message(self, message: dict) -> None:
        answer = {
            "id": "1",
            "object": "chat.completion",
            "created": 1,
            "model": "fake",
            "choices": [{"index": 0, "finish_reason": "stop", "message": message}],
            "usage": {"prompt_tokens": 100, "completion_tokens": 10, "total_tokens": 110},
        }
        self.script.append((200, {}, answer))

    def error(self, status: int, message: str, **headers: str) -> None:
        self.script.append((status, headers, {"error": {"message": message, "code": status}}))


@pytest.fixture
def llm():
    LLMClient._recent.clear()
    fake = FakeLLM()
    yield fake
    fake.server.shutdown()
    fake.server.server_close()


@pytest.fixture
def settings(llm, tmp_path):
    def make(**changes) -> Settings:
        values = {
            "llm_api_key": "test-key",
            "llm_base_url": llm.url,
            "llm_model": "fake-a",
            "llm_timeout_seconds": 5,
            "llm_max_retries": 1,
            "app_data_dir": tmp_path / "app",
        }
        return Settings(_env_file=None, **(values | changes))

    return make
