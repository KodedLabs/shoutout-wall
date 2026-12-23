"""Moderation. Everything here needs the ADMIN_TOKEN."""

import hmac
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path, Request, Response

from .ratelimit import client_key
from .shoutouts import MAX_ID


def require_admin(request: Request) -> None:
    expected = request.app.state.settings.admin_token
    if expected is None:
        raise HTTPException(403, "admin_disabled")
    limiter = request.app.state.admin_failures
    key = client_key(request)
    if wait := limiter.retry_after(key):
        raise HTTPException(429, "rate_limited", headers={"Retry-After": str(wait)})
    scheme, _, given = request.headers.get("authorization", "").partition(" ")
    # Compared as bytes: compare_digest refuses non-ASCII strings.
    matches = hmac.compare_digest(given.strip().encode(), expected.encode())
    if scheme.lower() != "bearer" or not matches:
        limiter.spend(key)
        raise HTTPException(401, "unauthorized", headers={"WWW-Authenticate": "Bearer"})


router = APIRouter(prefix="/api/admin", dependencies=[Depends(require_admin)])


@router.get("/session", status_code=204)
async def check_token() -> Response:
    """Lets the admin page check a token before showing the list."""
    return Response(status_code=204)


@router.delete("/shoutouts/{shoutout_id}", status_code=204)
async def delete_shoutout(
    request: Request, shoutout_id: Annotated[int, Path(ge=1, le=MAX_ID)]
) -> Response:
    state = request.app.state
    async with state.write_lock:
        deleted, total = await state.db.delete(shoutout_id)
        if not deleted:
            raise HTTPException(404, "not_found")
        state.hub.publish("deleted", {"id": shoutout_id, "total": total})
    return Response(status_code=204)
