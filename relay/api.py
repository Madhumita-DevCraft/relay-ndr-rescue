import logging
import os
import secrets

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, SecretStr

from . import service
from .store import engine, run
from .tms import Rejected, Uncertain

for name in ("httpx", "httpcore", "uvicorn.access"):
    logging.getLogger(name).setLevel(logging.WARNING)


class Start(BaseModel):
    awb: str = Field(pattern=r"^[a-zA-Z0-9_-]{1,128}$")
    tms_api_key: SecretStr = Field(min_length=1, max_length=512)


class Turn(BaseModel):
    text: str = Field(min_length=1, max_length=2000)


def create(enabled: bool):
    app = FastAPI(openapi_url=None, redirect_slashes=False)

    @app.middleware("http")
    async def safe(request, call_next):
        trace = secrets.token_hex(12)
        try:
            result = await call_next(request)
        except Exception:
            result = JSONResponse({"error": "unavailable"}, 503)
        result.headers["X-Request-ID"] = trace
        result.headers["Cache-Control"] = "no-store"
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
            run(db, "SELECT id FROM operations LIMIT 0")
        return {"ready": True}

    if enabled:
        base = "/api/eval/conversations"

        @app.post(base)
        def start(data: Start):
            key = data.tms_api_key.get_secret_value()
            if not key.isascii() or not key.isprintable() or " " in key:
                raise Rejected()
            return service.start(key, data.awb)

        @app.post(base + "/{cid}/messages")
        def message(cid: str, data: Turn):
            return service.turn(cid, data.text)

    return app


flag = os.getenv("ENABLE_EVAL", "false").lower()
if flag not in ("true", "false"):
    raise ValueError("Invalid ENABLE_EVAL")
app = create(flag == "true")
