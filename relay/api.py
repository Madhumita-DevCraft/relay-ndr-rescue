import asyncio
import logging
import os
import secrets
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, SecretStr

from . import service
from .jobs import tick
from .store import engine, expire_credentials, run
from .timing import schedule
from .tms import Rejected, Uncertain
from .web import router

for name in ("httpx", "httpcore", "uvicorn.access"):
    logging.getLogger(name).setLevel(logging.WARNING)


class Start(BaseModel):
    awb: str = Field(pattern=r"^[a-zA-Z0-9_-]{1,128}$")
    tms_api_key: SecretStr = Field(min_length=1, max_length=512)


class Turn(BaseModel):
    text: str = Field(min_length=1, max_length=2000)


@asynccontextmanager
async def lifespan(app):
    schedule()
    done = asyncio.Event()

    async def loop():
        cleanup_at = 0.0
        while not done.is_set():
            try:
                await asyncio.to_thread(tick)
                now = asyncio.get_running_loop().time()
                if now >= cleanup_at:
                    await asyncio.to_thread(expire_credentials)
                    cleanup_at = now + 300
            except Exception:
                logging.getLogger("uvicorn.error").warning("scheduler tick failed")
            try:
                await asyncio.wait_for(done.wait(), timeout=10)
            except TimeoutError:
                pass

    async def feed():
        from .poll import poll

        while not done.is_set():
            try:
                await asyncio.to_thread(poll, os.environ["OPS_TMS_KEY"])
            except Exception:
                logging.getLogger("uvicorn.error").warning("feed unavailable")
            try:
                await asyncio.wait_for(done.wait(), timeout=300)
            except TimeoutError:
                pass

    poller = (
        asyncio.create_task(feed())
        if os.getenv("OPS_TMS_KEY") and os.getenv("OPS_SECRET") and app.state.enabled
        else None
    )
    task = asyncio.create_task(loop()) if app.state.enabled else None
    try:
        yield
    finally:
        done.set()
        if task:
            await task
        if poller:
            poller.cancel()


def create(enabled: bool):
    app = FastAPI(openapi_url=None, redirect_slashes=False, lifespan=lifespan)
    app.state.enabled = enabled or os.getenv("ENABLE_WEB", "true") == "true"
    if os.getenv("ENABLE_WEB", "true") == "true":
        app.include_router(router)

    @app.middleware("http")
    async def safe(request, call_next):
        trace = secrets.token_hex(12)
        try:
            result = await call_next(request)
        except Exception:
            result = JSONResponse({"error": "unavailable"}, 503)
        result.headers["X-Request-ID"] = trace
        result.headers["Cache-Control"] = "no-store"
        result.headers["Referrer-Policy"] = "no-referrer"
        result.headers["X-Content-Type-Options"] = "nosniff"
        result.headers["Content-Security-Policy"] = (
            "default-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'; img-src 'self' data:"
        )
        logging.getLogger("uvicorn.error").info(
            '{"request":"%s","status":%d}', trace, result.status_code
        )
        return result

    @app.exception_handler(RequestValidationError)
    async def invalid(request, exc):
        return JSONResponse({"error": "invalid request"}, 422)

    @app.exception_handler(Rejected)
    async def rejected(request, exc):
        return JSONResponse({"error": "unavailable case"}, 404)

    @app.exception_handler(Uncertain)
    async def busy(request, exc):
        return JSONResponse({"error": "temporarily unavailable"}, 503)

    @app.get("/health")
    def health():
        return {"ok": True}

    @app.get("/ready")
    def ready():
        with engine.connect() as db:
            run(db, "SELECT finished FROM operations LIMIT 0")
        return {"ready": True}

    @app.get("/version")
    def version():
        return {
            "revision": os.getenv("RELEASE_SHA")
            or os.getenv("RENDER_GIT_COMMIT")
            or os.getenv("RAILWAY_GIT_COMMIT_SHA", "local"),
            "evaluator": enabled,
        }

    if enabled:
        base = "/api/eval/conversations"

        @app.post(base)
        def start(data: Start):
            key = data.tms_api_key.get_secret_value()
            if not key.isascii() or not key.isprintable() or " " in key:
                raise Rejected()
            if key.startswith("demo:") or key == os.getenv("OPS_TMS_KEY"):
                raise Rejected()
            return service.start(key, data.awb)

        @app.post(base + "/{cid}/messages")
        def message(cid: str, data: Turn):
            return service.turn(cid, data.text)

    if Path("dist/index.html").exists():
        app.mount("/assets", StaticFiles(directory="dist/assets"))

        @app.get("/")
        def index():
            return FileResponse("dist/index.html")

    return app


flag = os.getenv("ENABLE_EVAL", "false").lower()
if flag not in ("true", "false"):
    raise ValueError("Invalid ENABLE_EVAL")
app = create(flag == "true")
