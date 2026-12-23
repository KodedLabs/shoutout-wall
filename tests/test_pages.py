import re
from pathlib import Path

import pytest

FRONTEND = Path(__file__).parent.parent / "frontend"


@pytest.mark.parametrize("path", ["/", "/wall", "/admin"])
def test_page_and_everything_it_links_to(client, path):
    page = client.get(path)
    assert page.status_code == 200
    assert page.headers["cache-control"] == "no-cache"
    files = set(re.findall(r'(?:src|href)="(/static/[^"]+)"', page.text))
    assert files
    for file in files:
        response = client.get(file)
        assert response.status_code == 200, file
        assert response.headers["cache-control"] == "no-cache"


def test_nothing_is_loaded_from_elsewhere():
    for file in FRONTEND.rglob("*"):
        if file.suffix in {".html", ".css", ".js"}:
            assert not re.search(r"https?://(?!www\.w3\.org)", file.read_text()), file


def test_pages_have_nothing_the_content_policy_would_block():
    for file in FRONTEND.glob("*.html"):
        text = file.read_text()
        assert "style=" not in text and "<style" not in text and " onclick" not in text
        assert all("src=" in tag for tag in re.findall(r"<script[^>]*>", text))


def test_files_outside_the_frontend_are_not_served(client):
    assert client.get("/static/../app/main.py").status_code == 404
    assert client.get("/static/%2e%2e/requirements.txt").status_code == 404
