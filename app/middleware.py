"""Plain ASGI middleware. Unlike BaseHTTPMiddleware it does not buffer or wrap
streaming responses, which the live stream depends on."""

import json
import time
import uuid

from .logs import log

MAX_BODY_BYTES = 8 * 1024

SECURITY_HEADERS = [
    (
        b"content-security-policy",
        b"default-src 'self'; object-src 'none'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'",
    ),
    (b"x-content-type-options", b"nosniff"),
    (b"x-frame-options", b"DENY"),
    (b"referrer-policy", b"no-referrer"),
    (b"permissions-policy", b"camera=(), microphone=(), geolocation=()"),
]


async def send_json(send, status: int, body: dict) -> None:
    data = json.dumps(body).encode()
    headers = [(b"content-type", b"application/json"), (b"content-length", str(len(data)).encode())]
    await send({"type": "http.response.start", "status": status, "headers": headers})
    await send({"type": "http.response.body", "body": data})


class RequestLog:
    """Logs each request, adds the security headers and turns a crash into a JSON 500."""

    def __init__(self, app) -> None:
        self.app = app

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        request_id = uuid.uuid4().hex
        started = time.perf_counter()
        status = None

        async def send_with_headers(message) -> None:
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
                message["headers"] = [
                    *message.get("headers", []),
                    *SECURITY_HEADERS,
                    (b"x-request-id", request_id.encode()),
                ]
            await send(message)

        def fields() -> dict:
            # The route template, never the raw path: a path can hold anything.
            route = getattr(scope.get("route"), "path", None)
            if route is None:
                route = "/static/*" if scope["path"].startswith("/static/") else "unmatched"
            return {
                "requestId": request_id,
                "method": scope["method"],
                "route": route,
                "status": status,
                "durationMs": round((time.perf_counter() - started) * 1000, 1),
            }

        try:
            await self.app(scope, receive, send_with_headers)
        except Exception:
            crashed_early = status is None
            if crashed_early:
                await send_json(send_with_headers, 500, {"error": "internal"})
            log.error("request failed", exc_info=True, extra=fields())
            if not crashed_early:
                raise
        else:
            log.info("request", extra=fields())


class BodyLimit:
    """Reads the request body up to a small limit before the app sees it."""

    def __init__(self, app) -> None:
        self.app = app

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] != "http" or scope["method"] in ("GET", "HEAD"):
            return await self.app(scope, receive, send)
        body = b""
        more = True
        while more:
            message = await receive()
            if message["type"] == "http.disconnect":
                return
            body += message.get("body", b"")
            more = message.get("more_body", False)
            if len(body) > MAX_BODY_BYTES:
                return await send_json(send, 413, {"error": "too_large"})
        replayed = False

        async def replay():
            nonlocal replayed
            if replayed:
                return await receive()
            replayed = True
            return {"type": "http.request", "body": body, "more_body": False}

        await self.app(scope, replay, send)
