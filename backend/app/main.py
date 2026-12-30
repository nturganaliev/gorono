import logging
from collections.abc import Awaitable, Callable
from uuid import uuid4

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1.router import api_router
from app.core.config import get_settings
from app.core.errors import handle_unexpected, register_error_handlers

logger = logging.getLogger("app.access")


def create_app() -> FastAPI:
    logging.basicConfig(format="%(levelname)s %(name)s %(message)s")
    logging.getLogger("app").setLevel(logging.INFO)
    settings = get_settings()
    docs_enabled = settings.app_env != "production"
    app = FastAPI(
        title="Gorono Platform API",
        version="0.1.0",
        docs_url="/api/v1/docs" if docs_enabled else None,
        openapi_url="/api/v1/openapi.json" if docs_enabled else None,
        redoc_url=None,
    )

    @app.middleware("http")
    async def request_context(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        request.state.request_id = str(uuid4())
        try:
            response = await call_next(request)
        except Exception as exc:
            response = handle_unexpected(request, exc)
        response.headers["X-Request-ID"] = request.state.request_id
        # Replaces uvicorn's access log: query strings can hold names and emails.
        # When somebody without an account opened or answered a survey is nobody's business.
        if not request.url.path.startswith("/api/v1/public/") or response.status_code >= 500:
            logger.info(
                "%s %s %s request_id=%s",
                request.method,
                request.url.path,
                response.status_code,
                request.state.request_id,
            )
        return response

    # Added last so it is outermost and also covers error responses.
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[settings.app_base_url],
        allow_credentials=True,  # the refresh token cookie
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        allow_headers=["Authorization", "Content-Type"],
        expose_headers=["X-Request-ID"],
    )
    register_error_handlers(app)
    app.include_router(api_router, prefix="/api/v1")
    return app
