import json

from fastapi.testclient import TestClient

from gateway.config import GatewayConfig
from gateway.server import create_app
from gateway.upstream import MockUpstream


def _client():
    upstream = MockUpstream()
    app = create_app(config=GatewayConfig(upstream="mock"), upstream=upstream)
    return TestClient(app), upstream


def test_healthz():
    client, _ = _client()
    r = client.get("/healthz")
    assert r.status_code == 200
    assert r.json()["upstream"] == "mock"


def test_pii_never_reaches_upstream():
    client, upstream = _client()
    r = client.post(
        "/v1/chat/completions",
        json={
            "model": "test",
            "messages": [
                {"role": "user",
                 "content": "I am Alice Chen, alice@acme.io, re Project BLUEJAY."}
            ],
        },
    )
    assert r.status_code == 200
    blob = json.dumps(upstream.outbox)
    assert "alice@acme.io" not in blob
    assert "Alice Chen" not in blob
    assert "Project BLUEJAY" not in blob


def test_placeholders_are_reversed_on_reply():
    client, _ = _client()
    r = client.post(
        "/v1/chat/completions",
        json={
            "model": "test",
            "messages": [
                {"role": "user",
                 "content": "Email alice@acme.io about JIRA-42."}
            ],
        },
    )
    assert r.status_code == 200
    reply = r.json()["choices"][0]["message"]["content"]
    assert "alice@acme.io" in reply
    assert "JIRA-42" in reply
    # And the placeholders themselves should not be visible to the client.
    assert "<EMAIL_" not in reply
    assert "<TICKET_" not in reply


def test_no_pii_request_passes_through():
    client, upstream = _client()
    r = client.post(
        "/v1/chat/completions",
        json={
            "model": "test",
            "messages": [{"role": "user", "content": "What is 2 + 2?"}],
        },
    )
    assert r.status_code == 200
    blob = json.dumps(upstream.outbox)
    assert "2 + 2" in blob
