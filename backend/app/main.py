import logging
import time
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, PlainTextResponse

from app.api.enterprise_routes import router as enterprise_router
from app.api.ml_routes import router as ml_router
from app.api.routes import router as api_router
from app.core.config import get_settings
from app.core.logging import configure_logging
from app.core.metrics import metrics_registry
from app.db.session import Base, engine
from app.services.job_queue import shutdown_executor

logger = logging.getLogger("termlens")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    settings = get_settings()
    settings.validate_runtime_settings()
    configure_logging(settings.debug)
    # Create tables cleanly for SQLite/dev; Alembic migrations manage prod Postgres
    Base.metadata.create_all(bind=engine)
    logger.info("TermLens API started (env=%s, ai_provider=%s)", settings.environment, settings.ai_provider)
    yield
    shutdown_executor(wait=True)


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        description="Production-grade Loan, Mortgage & Credit Agreement Decoder with deterministic financial math and cited AI extraction.",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def request_context_middleware(request: Request, call_next):
        req_id = request.headers.get("x-request-id") or str(uuid.uuid4())[:12]
        start = time.perf_counter()
        response = await call_next(request)
        elapsed_ms = (time.perf_counter() - start) * 1000
        metrics_registry.observe_http(request.method, request.url.path, response.status_code, elapsed_ms)
        response.headers["X-Request-ID"] = req_id
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        logger.info(
            "%s %s -> %s (%.1fms)",
            request.method,
            request.url.path,
            response.status_code,
            elapsed_ms,
            extra={"request_id": req_id},
        )
        return response

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(request: Request, exc: Exception):
        logger.exception("Unhandled error on %s %s: %s", request.method, request.url.path, exc)
        return JSONResponse(
            status_code=500,
            content={"detail": "An internal server error occurred."},
        )

    @app.get("/metrics", include_in_schema=False)
    def prometheus_metrics():
        return PlainTextResponse(metrics_registry.render_prometheus(), media_type="text/plain; version=0.0.4")

    app.include_router(api_router)
    app.include_router(ml_router)
    app.include_router(enterprise_router)
    return app


app = create_app()
