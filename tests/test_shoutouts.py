import pytest

GOOD = {"name": "Ada", "message": "Happy new year!"}


def post(client, address="198.51.100.1", **changes):
    return client.post("/api/shoutouts", json=GOOD | changes, headers={"X-Real-IP": address})


def test_post_and_list(client):
    response = post(client, name="  Ada  ", message="so\n\nproud", paper="pink", sticker="fire")
    assert response.status_code == 201
    created = response.json()
    assert (created["name"], created["message"]) == ("Ada", "so proud")
    assert (created["paper"], created["sticker"]) == ("pink", "fire")
    assert client.get("/api/shoutouts").json() == {"items": [created], "total": 1, "next_before": None}


def test_markup_and_sql_are_just_text(client):
    text = "<script>alert(1)</script>'; DROP TABLE shoutouts; --"
    assert post(client, message=text).json()["message"] == text
    assert client.get("/api/shoutouts").json()["total"] == 1


@pytest.mark.parametrize(
    ("changes", "fields"),
    [
        ({"name": "   "}, {"name": "required"}),
        ({"message": "\u200b"}, {"message": "required"}),
        ({"name": "x" * 41}, {"name": "too_long"}),
        ({"message": "x" * 201}, {"message": "too_long"}),
        ({"name": None}, {"name": "invalid"}),
        ({"paper": "url(evil)"}, {"paper": "invalid"}),
        ({"sticker": "💣"}, {"sticker": "invalid"}),
    ],
)
def test_validation(client, changes, fields):
    response = post(client, **changes)
    assert response.status_code == 422
    assert response.json() == {"error": "invalid", "fields": fields}


def test_limits_count_characters_not_bytes(client):
    assert post(client, name="🎉" * 40, message="é" * 200).status_code == 201


def test_missing_and_malformed_bodies(client):
    assert client.post("/api/shoutouts", json={"name": "Ada"}).json()["fields"] == {"message": "required"}
    response = client.post("/api/shoutouts", content="{oops", headers={"Content-Type": "application/json"})
    assert response.status_code == 422
    # NUL and a lone surrogate are valid JSON escapes that the database cannot store.
    body = '{"name": "A\\u0000da", "message": "hi \\ud800 there"}'
    response = client.post("/api/shoutouts", content=body, headers={"Content-Type": "application/json"})
    assert response.status_code == 201
    assert response.json()["message"] == "hi there"


def test_body_size_limit(client):
    assert post(client, message="x" * 9000).status_code == 413
    chunks = (b"x" * 1000 for _ in range(20))
    assert client.post("/api/shoutouts", content=chunks).status_code == 413


def test_pagination(client):
    ids = [post(client, address=f"198.51.100.{n}").json()["id"] for n in range(1, 6)]
    first = client.get("/api/shoutouts?limit=2").json()
    assert [item["id"] for item in first["items"]] == ids[:-3:-1]
    assert first["total"] == 5
    second = client.get(f"/api/shoutouts?limit=3&before={first['next_before']}").json()
    assert [item["id"] for item in second["items"]] == ids[2::-1]
    assert second["next_before"] is None
    for query in ("limit=0", "limit=101", "before=0", f"before={2**63}"):
        assert client.get(f"/api/shoutouts?{query}").status_code == 422


def test_rate_limit_is_per_address(client):
    codes = [post(client).status_code for _ in range(13)]
    assert codes == [201] * 12 + [429]
    limited = post(client)
    assert limited.json()["error"] == "rate_limited"
    assert 1 <= int(limited.headers["Retry-After"]) <= 5
    assert post(client, address="198.51.100.2").status_code == 201


def test_invalid_posts_do_not_use_up_the_limit(client):
    for _ in range(20):
        assert post(client, name="").status_code == 422
    assert post(client).status_code == 201


def test_database_failure_is_a_503(client):
    client.portal.call(client.app.state.db.close)
    assert post(client).status_code == 503
    response = client.get("/api/shoutouts")
    assert response.status_code == 503
    assert response.json() == {"error": "unavailable"}


def test_unexpected_error_is_a_plain_500(client, monkeypatch):
    async def boom(*_):
        raise KeyError("secret detail")

    monkeypatch.setattr(client.app.state.db, "page", boom)
    response = client.get("/api/shoutouts")
    assert response.status_code == 500
    assert response.json() == {"error": "internal"}
