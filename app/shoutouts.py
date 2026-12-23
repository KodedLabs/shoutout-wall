"""Reading and posting shoutouts."""

from datetime import datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, field_validator

from .ratelimit import client_key
from .text import clean, is_blank

NAME_MAX = 40
MESSAGE_MAX = 200
MAX_ID = 2**63 - 1

router = APIRouter(prefix="/api")


class NewShoutout(BaseModel):
    name: str
    message: str
    paper: Literal["tangerine", "pink", "sky", "lemon", "mint"] = "lemon"
    sticker: Literal["", "party", "heart", "fire", "clap", "laugh", "star"] = ""

    @field_validator("name")
    @classmethod
    def check_name(cls, value: str) -> str:
        return _checked(value, NAME_MAX)

    @field_validator("message")
    @classmethod
    def check_message(cls, value: str) -> str:
        return _checked(value, MESSAGE_MAX)


def _checked(value: str, limit: int) -> str:
    value = clean(value)
    if is_blank(value):
        raise ValueError("required")
    if len(value) > limit:
        raise ValueError("too_long")
    return value


class Shoutout(BaseModel):
    id: int
    name: str
    message: str
    paper: str
    sticker: str
    created_at: datetime


class Page(BaseModel):
    items: list[Shoutout]
    total: int
    next_before: int | None


@router.get("/shoutouts")
async def list_shoutouts(
    request: Request,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    before: Annotated[int | None, Query(ge=1, le=MAX_ID)] = None,
) -> Page:
    """Newest first. Pass next_before back as `before` to get the next page."""
    rows, total = await request.app.state.db.page(limit + 1, before or MAX_ID)
    items = [Shoutout(**row) for row in rows[:limit]]
    return Page(items=items, total=total, next_before=items[-1].id if len(rows) > limit else None)


@router.post("/shoutouts", status_code=201, response_model=Shoutout)
async def post_shoutout(request: Request, new: NewShoutout):
    limiter = request.app.state.post_limiter
    key = client_key(request)
    if wait := limiter.retry_after(key):
        return JSONResponse(
            {"error": "rate_limited", "retry_after": wait},
            status_code=429,
            headers={"Retry-After": str(wait)},
        )
    limiter.spend(key)
    # One write at a time, so open walls see events and totals in commit order.
    async with request.app.state.write_lock:
        row, total = await request.app.state.db.add(**new.model_dump())
        shoutout = Shoutout(**row)
        request.app.state.hub.publish(
            "created", {"shoutout": shoutout.model_dump(mode="json"), "total": total}
        )
    return shoutout
