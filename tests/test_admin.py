import pytest
from fastapi.testclient import TestClient

from app.main import app

from .conftest import ADMIN_TOKEN

GOOD = {"name": "Ada", "message": "Happy new year!"}
AUTH = {"Authorization": f"Bearer {ADMIN_TOKEN}"}


def test_delete(client):
    created = client.post("/api/shoutouts", json=GOOD).json()
    url = f"/api/admin/shoutouts/{created['id']}"
    assert client.get("/api/admin/session", headers=AUTH).status_code == 204
    assert client.delete(url, headers=AUTH).status_code == 204
    assert client.get("/api/shoutouts").json()["total"] == 0
    assert client.delete(url, headers=AUTH).status_code == 404
    assert client.delete(f"/api/admin/shoutouts/{2**63}", headers=AUTH).status_code == 422


@pytest.mark.parametrize(
    "headers",
    [
        {},
        {"Authorization": "Bearer"},
        {"Authorization": "Bearer wrong"},
        {"Authorization": ADMIN_TOKEN},
        {"Authorization": f"Basic {ADMIN_TOKEN}"},
        {"Authorization": "Bearer t\u00f6ken".encode("latin-1")},
    ],
)
def test_wrong_token(client, headers):
    created = client.post("/api/shoutouts", json=GOOD).json()
    response = client.delete(f"/api/admin/shoutouts/{created['id']}", headers=headers)
    assert response.status_code == 401
    assert response.json() == {"error": "unauthorized"}
    assert client.get("/api/shoutouts").json()["total"] == 1


def test_token_in_the_url_is_not_accepted(client):
    assert client.get(f"/api/admin/session?token={ADMIN_TOKEN}").status_code == 401


@pytest.mark.parametrize("value", [None, "", "   "])
def test_disabled_without_a_token(monkeypatch, value):
    if value is None:
        monkeypatch.delenv("ADMIN_TOKEN")
    else:
        monkeypatch.setenv("ADMIN_TOKEN", value)
    with TestClient(app) as client:
        for headers in ({}, {"Authorization": "Bearer "}, {"Authorization": "Bearer None"}, AUTH):
            for method, path in (("GET", "session"), ("DELETE", "shoutouts/1")):
                response = client.request(method, f"/api/admin/{path}", headers=headers)
                assert response.status_code == 403
                assert response.json() == {"error": "admin_disabled"}


def test_guessing_is_slowed_down(client):
    wrong = {"Authorization": "Bearer wrong"}
    codes = [client.get("/api/admin/session", headers=wrong).status_code for _ in range(11)]
    assert codes == [401] * 10 + [429]
