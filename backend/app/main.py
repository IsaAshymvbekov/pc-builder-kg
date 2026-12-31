import logging

import redis
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text

from app.api.v1 import admin, auto_build, builds, catalog, orders
from app.core.config import get_settings
from app.core.errors import AppError
from app.db.session import get_engine

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
log = logging.getLogger("app")


def _error(status: int, code: str, message: str, details=None) -> JSONResponse:
    return JSONResponse({"error": {"code": code, "message": message, "details": details or {}}}, status)


def create_app() -> FastAPI:
    s = get_settings()
    app = FastAPI(title="PC Builder KG API", version="0.1.0",
                  docs_url=None if s.is_production else "/docs", redoc_url=None)
    app.add_middleware(CORSMiddleware, allow_origins=s.cors_origins, allow_credentials=True,
                       allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
                       allow_headers=["Content-Type", "X-Edit-Token"])

    @app.exception_handler(AppError)
    async def app_error(_: Request, e: AppError):
        return _error(e.status_code, e.code, e.message, e.details)

    @app.exception_handler(RequestValidationError)
    async def invalid(_: Request, e: RequestValidationError):
        fields = [{"field": ".".join(map(str, x["loc"][1:])), "message": x["msg"]} for x in e.errors()]
        return _error(422, "validation_error", "Проверьте данные запроса", {"fields": fields})

    @app.exception_handler(Exception)
    async def crash(request: Request, e: Exception):
        log.exception("unhandled error path=%s", request.url.path, exc_info=e)
        return _error(500, "internal_error", "Внутренняя ошибка сервера")

    @app.get("/health/live", tags=["health"])
    def live():
        return {"status": "ok"}

    @app.get("/health/ready", tags=["health"])
    def ready():
        checks = {}
        try:
            with get_engine().connect() as c:
                c.execute(text("SELECT 1"))
            checks["database"] = "ok"
        except Exception:
            checks["database"] = "down"
        try:
            redis.Redis.from_url(s.redis_url, socket_connect_timeout=1, socket_timeout=1).ping()
            checks["redis"] = "ok"
        except Exception:
            checks["redis"] = "down"  # degraded, not fatal: the catalogue works without it
        ok = checks["database"] == "ok"
        return JSONResponse({"status": "ok" if ok else "down", "checks": checks}, 200 if ok else 503)

    for router in (catalog.router, builds.router, auto_build.router, orders.public, admin.auth, admin.router,
                   orders.private):
        app.include_router(router, prefix="/api/v1")
    return app


app = create_app()
