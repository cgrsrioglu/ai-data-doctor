import json

import pytest
from fastapi.testclient import TestClient

from ai_data_doctor.web.app import create_app

from .conftest import orders

DAMAGED = orders(r2="S002; İzmir;102,50;03.04.2026", r3="S003;istanbul;N/A;04.04.2026")


@pytest.fixture
def client(settings):
    app = create_app(settings(llm_api_key=""))
    with TestClient(app) as client:
        yield client
    app.state.service.store.close()


def upload(client, data=DAMAGED, name="ş <b>.csv"):
    body = client.post("/api/upload", files={"file": (name, data)}).json()
    return client.post(f"/api/sessions/{body['id']}/analyze", json={}).json()


def test_whole_journey(client):
    state = upload(client)
    base = f"/api/sessions/{state['id']}"
    assert state["mode"] == "rules"
    safe = {p["id"]: p["options"][0]["fingerprint"] for p in state["proposals"]}
    state = client.post(f"{base}/approve-safe", json={"approvals": safe}).json()
    assert {o["title"] for o in state["operations"]} == {"Remove extra and invisible spaces"}
    assert len(state["skipped"]) == 2  # The risky repairs were not accepted as a group.
    pending = next(p for p in state["proposals"] if p["status"] == "pending")
    body = {"fingerprint": pending["options"][0]["fingerprint"], "remember": True}
    state = client.post(f"{base}/proposals/{pending['id']}", json=body).json()
    assert len(client.get("/api/memory").json()) == 1
    result = client.get(f"{base}/results").json()
    assert result["verification"]["passed"] and len(result["changes"]) == 2
    assert client.get(f"{base}/download/file").status_code == 200
    html = client.get(f"{base}/download/report.html").text
    assert "<b>" not in html and "Rules only" in html
    assert client.get(f"{base}/download/report.json").json()["analysis"].startswith("Rules only")
    state = client.post(f"{base}/operations/o1/undo").json()
    assert not state["operations"][0]["active"]
    assert client.delete(base).status_code == 200
    assert client.get(base).status_code == 404


def test_messages_for_users(client):
    response = client.post("/api/upload", files={"file": ("a.txt", b"x")})
    assert (response.status_code, response.json()["detail"]) == (422, "Only .csv and .xlsx files are supported.")
    assert client.get("/api/sessions/..%2f..").status_code == 404
    state = upload(client)
    preview = client.post(f"/api/sessions/{state['id']}/agent/preview", json={}).json()
    start = client.post(f"/api/sessions/{state['id']}/agent", json={"digest": preview["digest"]})
    assert start.status_code == 503 and "No API key" in start.json()["detail"]


def test_other_websites_are_refused(client):
    assert client.get("/api/config", headers={"host": "evil.example"}).status_code == 403
    assert client.post("/api/samples/x", headers={"origin": "https://evil.example"}).status_code == 403


def test_pages_and_samples(client):
    page = client.get("/")
    assert page.status_code == 200 and "script-src 'self'" in page.headers["content-security-policy"]
    config = client.get("/api/config").json()
    assert "key" not in json.dumps(config)
    assert len(config["samples"]) == 3
    for sample in config["samples"]:
        assert client.post(f"/api/samples/{sample['id']}").status_code == 200
