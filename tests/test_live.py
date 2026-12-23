"""The stream is tested against a real server process, because the in-process
test client buffers whole responses."""

import asyncio
import json
import os
import signal
import socket
import subprocess
import sys
import time
from pathlib import Path

import httpx
import pytest

from app.live import QUEUE_SIZE, Hub

GOOD = {"name": "Ada", "message": "Happy new year!"}


@pytest.fixture
def server(environment):
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    process = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", str(port)],
        cwd=Path(__file__).parent.parent,
        env=os.environ.copy(),
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    with httpx.Client(base_url=f"http://127.0.0.1:{port}", timeout=10) as http:
        for _ in range(100):
            try:
                http.get("/healthz")
                break
            except httpx.TransportError:
                time.sleep(0.1)
        yield process, http
    if process.poll() is None:
        process.kill()
    process.communicate()


def events(response):
    name = None
    for line in response.iter_lines():
        if line.startswith("event: "):
            name = line[7:]
        elif line.startswith("data: "):
            yield name, json.loads(line[6:])


def test_new_shoutouts_reach_every_open_stream(server):
    _, http = server
    with http.stream("GET", "/api/stream") as one, http.stream("GET", "/api/stream") as two:
        assert one.headers["content-type"].startswith("text/event-stream")
        assert one.headers["x-accel-buffering"] == "no"
        streams = [events(one), events(two)]
        assert [next(stream)[0] for stream in streams] == ["ready", "ready"]
        created = http.post("/api/shoutouts", json=GOOD).json()
        for stream in streams:
            assert next(stream) == ("created", {"shoutout": created, "total": 1})


def test_deletes_reach_open_streams(server):
    _, http = server
    created = http.post("/api/shoutouts", json=GOOD).json()
    with http.stream("GET", "/api/stream") as response:
        stream = events(response)
        assert next(stream)[0] == "ready"
        deleted = http.delete(
            f"/api/admin/shoutouts/{created['id']}",
            headers={"Authorization": f"Bearer {os.environ['ADMIN_TOKEN']}"},
        )
        assert deleted.status_code == 204
        assert next(stream) == ("deleted", {"id": created["id"], "total": 0})


def test_stops_quickly_with_a_stream_open(server):
    process, http = server
    with http.stream("GET", "/api/stream") as response:
        stream = events(response)
        assert next(stream)[0] == "ready"
        process.send_signal(signal.SIGTERM)
        assert list(stream) == []  # ended cleanly, not cut off
        output, _ = process.communicate(timeout=5)
    for line in output.splitlines():
        json.loads(line)
    assert "Finished server process" in output


def test_slow_stream_is_ended_instead_of_growing():
    async def scenario():
        hub = Hub()
        slow = hub.stream("slow")
        assert "ready" in await anext(slow)
        for number in range(QUEUE_SIZE + 1):
            hub.publish("created", {"n": number})
        assert len(hub) == 0
        assert [text async for text in slow] == []

    asyncio.run(scenario())


def test_heartbeat_and_cleanup(monkeypatch):
    monkeypatch.setattr("app.live.HEARTBEAT_SECONDS", 0.01)

    async def scenario():
        hub = Hub()
        stream = hub.stream("a")
        await anext(stream)
        assert "ping" in await anext(stream)
        assert len(hub) == 1
        await stream.aclose()
        assert len(hub) == 0

    asyncio.run(scenario())


def test_stream_limits(monkeypatch, client):
    monkeypatch.setattr("app.live.MAX_STREAMS_PER_CLIENT", 0)
    response = client.get("/api/stream")
    assert response.status_code == 503
    assert response.json() == {"error": "busy"}
