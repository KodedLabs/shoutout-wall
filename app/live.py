"""Live updates over server-sent events.

Subscribers live in this process's memory, so the app must run as a single
process. That is how Ship starts it.
"""

import asyncio
import json
import signal
import threading
from collections.abc import AsyncIterator, Callable

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse, Response, StreamingResponse

from .ratelimit import client_key

# Below nginx's 60 second proxy_read_timeout, and quick enough for the page to
# notice a dead connection.
HEARTBEAT_SECONDS = 15
QUEUE_SIZE = 100
# nginx is set to 1024 connections and a proxied stream takes two of them.
MAX_STREAMS = 300
MAX_STREAMS_PER_CLIENT = 60

router = APIRouter(prefix="/api")


class Hub:
    def __init__(self) -> None:
        self.closed = False
        self._streams: dict[asyncio.Queue, str] = {}  # queue -> client key

    def __len__(self) -> int:
        return len(self._streams)

    def has_room(self, client: str) -> bool:
        mine = sum(1 for key in self._streams.values() if key == client)
        return not self.closed and len(self) < MAX_STREAMS and mine < MAX_STREAMS_PER_CLIENT

    def publish(self, event: str, data: dict) -> None:
        text = f"event: {event}\ndata: {json.dumps(data)}\n\n"
        for queue in list(self._streams):
            try:
                queue.put_nowait(text)
            except asyncio.QueueFull:
                # Too slow to keep up. End the stream: the page reconnects and
                # loads the current list, so nothing is lost.
                self._end(queue)

    def close(self) -> None:
        self.closed = True
        for queue in list(self._streams):
            self._end(queue)

    def _end(self, queue: asyncio.Queue) -> None:
        self._streams.pop(queue, None)
        while not queue.empty():
            queue.get_nowait()
        queue.put_nowait(None)

    async def stream(self, client: str) -> AsyncIterator[str]:
        if self.closed:
            return
        queue: asyncio.Queue[str | None] = asyncio.Queue(QUEUE_SIZE)
        self._streams[queue] = client
        try:
            # Sent only once subscribed. The page loads the list after this, so
            # a shoutout is either in that list or arrives as an event.
            yield "event: ready\ndata: {}\n\n"
            while True:
                try:
                    text = await asyncio.wait_for(queue.get(), HEARTBEAT_SECONDS)
                except TimeoutError:
                    text = "event: ping\ndata: {}\n\n"
                if text is None:
                    return
                yield text
        finally:
            self._streams.pop(queue, None)


def close_on_shutdown(hub: Hub) -> Callable[[], None]:
    """End open streams as soon as the process is told to stop.

    Uvicorn waits for open responses before it runs the lifespan shutdown, and a
    live stream never finishes by itself, so the signal has to be seen earlier.
    Returns a function that puts the previous handlers back.
    """
    if threading.current_thread() is not threading.main_thread():
        return lambda: None  # signals only reach the main thread; tests run elsewhere
    loop = asyncio.get_running_loop()
    previous = {}

    def handle(number, frame) -> None:
        loop.call_soon_threadsafe(hub.close)
        if callable(previous[number]):
            previous[number](number, frame)

    for number in (signal.SIGTERM, signal.SIGINT):
        previous[number] = signal.signal(number, handle)

    def restore() -> None:
        for number, handler in previous.items():
            signal.signal(number, handler)

    return restore


@router.get("/stream")
async def stream(request: Request) -> Response:
    hub: Hub = request.app.state.hub
    client = client_key(request)
    if not hub.has_room(client):
        return JSONResponse({"error": "busy"}, status_code=503, headers={"Retry-After": "5"})
    return StreamingResponse(
        hub.stream(client),
        media_type="text/event-stream",
        # Tells nginx to pass each event on at once instead of buffering.
        headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
    )
