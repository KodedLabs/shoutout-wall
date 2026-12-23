"""Serves the pages and their files from frontend/."""

from pathlib import Path

from fastapi import APIRouter
from fastapi.responses import FileResponse
from starlette.staticfiles import StaticFiles

FRONTEND = Path(__file__).resolve().parent.parent / "frontend"

# Browsers may keep a copy but must check it, so a redeploy shows up at once.
REVALIDATE = {"Cache-Control": "no-cache"}

router = APIRouter()


class Assets(StaticFiles):
    def file_response(self, *args, **kwargs):
        response = super().file_response(*args, **kwargs)
        response.headers.update(REVALIDATE)
        return response


assets = Assets(directory=FRONTEND)


@router.get("/")
async def post_page() -> FileResponse:
    return FileResponse(FRONTEND / "index.html", headers=REVALIDATE)


@router.get("/wall")
async def wall_page() -> FileResponse:
    return FileResponse(FRONTEND / "wall.html", headers=REVALIDATE)


@router.get("/admin")
async def admin_page() -> FileResponse:
    return FileResponse(FRONTEND / "admin.html", headers=REVALIDATE)
