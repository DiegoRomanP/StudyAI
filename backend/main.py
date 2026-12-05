"""FastAPI application factory and entrypoint.

Run locally with:  ``uvicorn main:app --reload``  (from the ``backend`` dir).
"""

from __future__ import annotations

from contextlib import asynccontextmanager
import hmac

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text

from app.api.v1.router import api_router
from app.core.config import DEFAULT_SECRET_KEY, get_settings
from app.core.exceptions import (
    AuthenticationError,
    ConflictError,
    DailyLimitError,
    ForbiddenError,
    InsufficientCreditsError,
    LLMError,
    NotFoundError,
    PaymentGatewayError,
    PlanDocumentsUnavailableError,
    PlanLimitError,
    RateLimitError,
    StudyAIError,
    UnsupportedFileTypeError,
    ValidationError,
    WebhookError,
)
from app.core.logging import configure_logging, get_logger
from app.db.init_db import init_db
from app.db.session import SessionLocal
from app.llm.async_runner import shutdown_async_runner
from app.repositories.quiz_repository import QuizRepository
from app.services.adaptive_route_service import register_handlers as register_route_handlers
from app.services.plan_service import recover_interrupted_plans
from app.services.progress_service import register_handlers
from app.services.reinforcement_service import recover_interrupted_reinforcements

logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    configure_logging(settings.LOG_LEVEL)
    if settings.SECRET_KEY == DEFAULT_SECRET_KEY:
        logger.warning("SECRET_KEY is the default value: stored API keys are encrypted with a public key; set a random SECRET_KEY.")
    if not settings.RUNNING_IN_LAMBDA:
        init_db()
        with SessionLocal() as db:
            recover_interrupted_plans(db)
            recover_interrupted_reinforcements(db)
            QuizRepository(db).recover_interrupted_grading()
    register_handlers()
    register_route_handlers()
    logger.info("StudyAI backend ready.")
    try:
        yield
    finally:
        shutdown_async_runner()


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="StudyAI API",
        version="0.1.0",
        description="AI study-planning backend (MVP).",
        lifespan=lifespan,
        # The public API is not a browsable catalogue in production.
        docs_url=None if settings.is_saas_production else "/docs",
        redoc_url=None if settings.is_saas_production else "/redoc",
        openapi_url=None if settings.is_saas_production else "/openapi.json",
    )

    @app.middleware("http")
    async def _security_headers(request: Request, call_next):
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "no-referrer")
        if settings.is_saas_production:
            response.headers.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
        return response

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.CORS_ORIGINS,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def _verify_origin(request: Request, call_next):
        secret = get_settings().ORIGIN_VERIFY_SECRET
        if secret:
            provided = request.headers.get("X-Origin-Verify") or ""
            if not hmac.compare_digest(provided.encode("utf-8"), secret.encode("utf-8")):
                return JSONResponse(status_code=403, content={"detail": "Forbidden"})
        return await call_next(request)

    _register_exception_handlers(app)

    @app.get("/health", tags=["system"])
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/health/db", tags=["system"])
    def health_db():
        try:
            with SessionLocal() as db:
                db.execute(text("SELECT 1"))
        except Exception:
            return JSONResponse(status_code=503, content={"status": "error"})
        return {"status": "ok"}

    # Endpoints are mounted at the root to match docs/api_contract.yaml
    # (e.g. POST /documents/upload).
    app.include_router(api_router)
    return app


def _register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(NotFoundError)
    async def _not_found(_: Request, exc: NotFoundError) -> JSONResponse:
        return JSONResponse(status_code=404, content={"detail": str(exc)})

    @app.exception_handler(ValidationError)
    async def _validation(_: Request, exc: ValidationError) -> JSONResponse:
        return JSONResponse(status_code=400, content={"detail": str(exc)})

    @app.exception_handler(ConflictError)
    async def _conflict(_: Request, exc: ConflictError) -> JSONResponse:
        return JSONResponse(status_code=409, content={"detail": str(exc), "code": exc.code})

    @app.exception_handler(AuthenticationError)
    async def _auth(_: Request, exc: AuthenticationError) -> JSONResponse:
        return JSONResponse(
            status_code=401, content={"detail": str(exc), "code": exc.code}, headers={"WWW-Authenticate": "Bearer"}
        )

    @app.exception_handler(DailyLimitError)
    async def _daily_limit(_: Request, exc: DailyLimitError) -> JSONResponse:
        return JSONResponse(status_code=429, content={"detail": str(exc), "code": exc.code})

    @app.exception_handler(RateLimitError)
    async def _rate_limited(_: Request, exc: RateLimitError) -> JSONResponse:
        return JSONResponse(
            status_code=429,
            content={"detail": str(exc), "code": exc.code},
            headers={"Retry-After": str(exc.retry_after_seconds)},
        )

    @app.exception_handler(InsufficientCreditsError)
    async def _no_credits(_: Request, exc: InsufficientCreditsError) -> JSONResponse:
        return JSONResponse(status_code=402, content={"detail": str(exc), "code": exc.code})

    @app.exception_handler(PlanLimitError)
    async def _plan_limit(_: Request, exc: PlanLimitError) -> JSONResponse:
        return JSONResponse(status_code=403, content={"detail": str(exc), "code": exc.code})

    @app.exception_handler(ForbiddenError)
    async def _forbidden(_: Request, exc: ForbiddenError) -> JSONResponse:
        return JSONResponse(status_code=403, content={"detail": str(exc), "code": exc.code})

    @app.exception_handler(WebhookError)
    async def _webhook(_: Request, exc: WebhookError) -> JSONResponse:
        return JSONResponse(status_code=400, content={"detail": str(exc), "code": exc.code})

    @app.exception_handler(PaymentGatewayError)
    async def _gateway(_: Request, exc: PaymentGatewayError) -> JSONResponse:
        return JSONResponse(status_code=502, content={"detail": str(exc), "code": exc.code})

    @app.exception_handler(PlanDocumentsUnavailableError)
    async def _plan_documents(_: Request, exc: PlanDocumentsUnavailableError) -> JSONResponse:
        return JSONResponse(
            status_code=400,
            content={"detail": str(exc), "code": exc.code, "document_ids": exc.document_ids},
        )

    @app.exception_handler(UnsupportedFileTypeError)
    async def _unsupported(_: Request, exc: UnsupportedFileTypeError) -> JSONResponse:
        return JSONResponse(status_code=400, content={"detail": str(exc)})

    @app.exception_handler(LLMError)
    async def _llm(_: Request, exc: LLMError) -> JSONResponse:
        return JSONResponse(
            status_code=502,
            content={
                "detail": str(exc),
                "code": exc.code,
                "provider": exc.provider,
                "upstream_status": exc.upstream_status,
                "retryable": exc.retryable,
                "retry_after_seconds": exc.retry_after_seconds,
            },
        )

    @app.exception_handler(StudyAIError)
    async def _generic(_: Request, exc: StudyAIError) -> JSONResponse:
        logger.exception("Unhandled domain error")
        return JSONResponse(status_code=500, content={"detail": str(exc)})


app = create_app()
