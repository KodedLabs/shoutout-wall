import json

import pytest
from fastapi.testclient import TestClient

from app.main import app


def test_healthy_and_ready(client):
    assert client.get("/healthz").status_code == 200
    ready = client.get("/readyz")
    assert ready.status_code == 200
    assert ready.json() == {"status": "ready"}


def test_not_ready_without_database_but_still_alive(client):
    client.portal.call(client.app.state.db.close)
    ready = client.get("/readyz")
    assert ready.status_code == 503
    assert ready.json() == {"status": "unavailable", "failing": "database"}
    assert client.get("/healthz").status_code == 200


def test_starts_twice_on_the_same_database(environment):
    for _ in range(2):
        with TestClient(app) as client:
            assert client.get("/readyz").status_code == 200


def test_refuses_to_start_without_database_url(monkeypatch):
    monkeypatch.delenv("DATABASE_URL")
    with pytest.raises(RuntimeError, match="DATABASE_URL is not set"), TestClient(app):
        pass


def test_security_headers(client):
    headers = client.get("/healthz").headers
    assert "default-src 'self'" in headers["content-security-policy"]
    assert headers["x-content-type-options"] == "nosniff"
    assert client.get("/docs").status_code == 404


def test_logs_are_json_without_the_raw_path(client, capfd):
    from app import logs

    logs.configure()  # rebind to the captured stdout
    client.get("/healthz?secret=hunter2")
    client.get("/no-such-page-hunter2")
    out = capfd.readouterr().out
    entries = [json.loads(line) for line in out.splitlines()]
    assert [entry["route"] for entry in entries] == ["/healthz", "unmatched"]
    assert "hunter2" not in out
