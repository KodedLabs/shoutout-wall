import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException

from . import admin, live, logs, pages, shoutouts
from .config import Settings
from .db import DATABASE_ERRORS, Database
from .middleware import BodyLimit, RequestLog
from .ratelimit import RateLimiter

logs.configure()


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = Settings.from_env()
    if not settings.database_url:
        raise RuntimeError("DATABASE_URL is not set")
    db = Database(settings.database_url)
    try:
        await db.connect()
    except (*DATABASE_ERRORS, ValueError) as error:
        # "from None" keeps connection details out of the logged traceback.
        raise RuntimeError(f"could not connect to the database ({type(error).__name__})") from None
    app.state.settings = settings
    app.state.db = db
    # Generous on purpose: friends on one mobile network can share an address.
    app.state.post_limiter = RateLimiter(burst=12, refill_seconds=5)
    app.state.admin_failures = RateLimiter(burst=10, refill_seconds=6)
    app.state.write_lock = asyncio.Lock()
    app.state.hub = live.Hub()
    restore_signals = live.close_on_shutdown(app.state.hub)
    logs.log.info("ready")
    try:
        yield
    finally:
        app.state.hub.close()
        restore_signals()
        await db.close()


# The interactive docs load scripts from a CDN, so they are off.
app = FastAPI(title="Shoutout Wall", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(BodyLimit)
app.add_middleware(RequestLog)  # added last, so it is the outermost


async def database_unavailable(request: Request, error: Exception) -> JSONResponse:
    logs.log.error("database unavailable", extra={"errorType": type(error).__name__})
    return JSONResponse({"error": "unavailable"}, status_code=503)


for error_type in DATABASE_ERRORS:
    app.add_exception_handler(error_type, database_unavailable)


@app.exception_handler(HTTPException)
async def http_error(request: Request, error: HTTPException) -> JSONResponse:
    """Give errors one shape: {"error": "code"}."""
    code = {404: "not_found", 405: "method_not_allowed"}.get(error.status_code, error.detail)
    return JSONResponse({"error": code}, status_code=error.status_code, headers=error.headers)


@app.exception_handler(RequestValidationError)
async def invalid_request(request: Request, error: RequestValidationError) -> JSONResponse:
    """Name the fields that are wrong without echoing what was sent."""
    fields = {}
    for problem in error.errors():
        reason = str(problem.get("ctx", {}).get("error", ""))
        if problem["type"] == "missing":
            reason = "required"
        fields[str(problem["loc"][-1])] = reason or "invalid"
    return JSONResponse({"error": "invalid", "fields": fields}, status_code=422)


app.include_router(shoutouts.router)
app.include_router(live.router)
app.include_router(admin.router)
app.include_router(pages.router)
app.mount("/static", pages.assets)


@app.get("/healthz")
async def healthz() -> dict:
    return {"status": "ok"}


@app.get("/readyz")
async def readyz(request: Request) -> JSONResponse:
    try:
        await request.app.state.db.ping()
    except DATABASE_ERRORS:
        return JSONResponse({"status": "unavailable", "failing": "database"}, status_code=503)
    return JSONResponse({"status": "ready"})
