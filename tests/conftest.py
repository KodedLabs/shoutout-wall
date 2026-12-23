"""Tests need a throwaway PostgreSQL database named by TEST_DATABASE_URL.
Its shoutouts table is emptied before every test."""

import asyncio
import os

import asyncpg
import pytest
from fastapi.testclient import TestClient

DATABASE_URL = os.environ.get("TEST_DATABASE_URL")
if not DATABASE_URL:
    pytest.exit("Set TEST_DATABASE_URL to a throwaway database: its shoutouts are deleted.", 2)

from app.main import app  # noqa: E402

ADMIN_TOKEN = "test-admin-token"


@pytest.fixture(autouse=True)
def environment(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", DATABASE_URL)
    monkeypatch.setenv("ADMIN_TOKEN", ADMIN_TOKEN)

    async def reset():
        connection = await asyncpg.connect(DATABASE_URL)
        await connection.execute("DROP TABLE IF EXISTS shoutouts")
        await connection.close()

    asyncio.run(reset())


@pytest.fixture
def client(environment):
    with TestClient(app) as test_client:
        yield test_client
