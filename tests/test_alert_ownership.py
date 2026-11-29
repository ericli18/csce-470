import asyncio
import json
import sqlite3

import api


def request(method, path, token=None, body=None):
    headers = [(b"content-type", b"application/json")]
    if token is not None:
        headers.append((b"x-alertr-key", token.encode()))
    messages = []
    sent = False

    async def receive():
        nonlocal sent
        if not sent:
            sent = True
            return {"type": "http.request", "body": json.dumps(body).encode() if body else b"", "more_body": False}
        return {"type": "http.disconnect"}

    async def send(message):
        messages.append(message)

    scope = {"type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1", "method": method,
             "scheme": "http", "path": path, "raw_path": path.encode(), "query_string": b"",
             "headers": headers, "server": ("test", 80), "client": ("test", 1234)}
    asyncio.run(api.app(scope, receive, send))
    status = next(m["status"] for m in messages if m["type"] == "http.response.start")
    data = b"".join(m.get("body", b"") for m in messages if m["type"] == "http.response.body")
    return status, json.loads(data) if data else None


def test_alerts_are_isolated_and_legacy_alerts_claimed_once(tmp_path, monkeypatch):
    db_path = tmp_path / "alerts.db"
    monkeypatch.setattr(api, "DB_PATH", db_path)
    with sqlite3.connect(db_path) as conn:
        conn.execute("CREATE TABLE alerts (id INTEGER PRIMARY KEY, query TEXT NOT NULL, created_at TEXT NOT NULL)")
        conn.execute("INSERT INTO alerts (query, created_at) VALUES (?, ?)", ("legacy", "2026-01-01T00:00:00Z"))
    api.init_db()
    first, second = "a" * 64, "b" * 64

    assert request("GET", "/alerts")[0] == 422
    assert request("GET", "/alerts", "bad")[0] == 422
    status, legacy = request("GET", "/alerts", first)
    assert status == 200 and [a["query"] for a in legacy] == ["legacy"]
    assert request("GET", "/alerts", second) == (200, [])
    status, created = request("POST", "/alerts", first, {"query": "heart"})
    assert status == 201
    alert_id = created["id"]
    assert request("GET", f"/alerts/{alert_id}/feed", second)[0] == 404
    assert request("DELETE", f"/alerts/{alert_id}", second)[0] == 404
    assert len(request("GET", "/alerts", first)[1]) == 2
    assert request("DELETE", f"/alerts/{alert_id}", first)[0] == 204
    assert [a["query"] for a in request("GET", "/alerts", first)[1]] == ["legacy"]
