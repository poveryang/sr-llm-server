import json
import logging
import time
from collections.abc import Awaitable, Callable
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, Response
from fastapi.responses import JSONResponse

from app.api.routes import router
from app.config import get_settings


class UnicodeJSONResponse(JSONResponse):
    media_type = "application/json; charset=utf-8"

    def render(self, content) -> bytes:
        return json.dumps(
            content,
            ensure_ascii=False,
            allow_nan=False,
            indent=None,
            separators=(",", ":"),
        ).encode("utf-8")


def create_app() -> FastAPI:
    settings = get_settings()
    _configure_logging(settings.log_level)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        if not settings.api_token:
            logging.getLogger(__name__).warning(
                "API_TOKEN is empty; authorization is disabled for local development."
            )
        logging.getLogger(__name__).info(
            "service_started name=%s plan_version=%s",
            settings.service_name,
            settings.plan_version,
        )
        yield

    app = FastAPI(
        title="SR LLM Pipeline Planner",
        description="HTTP service that converts natural language video processing requests into Web-compatible algo_configs plans.",
        version=settings.plan_version,
        lifespan=lifespan,
        default_response_class=UnicodeJSONResponse,
    )

    @app.middleware("http")
    async def request_logger(
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        start = time.perf_counter()
        response = await call_next(request)
        duration_ms = (time.perf_counter() - start) * 1000
        logging.getLogger("request").info(
            "%s %s status=%s duration_ms=%.2f",
            request.method,
            request.url.path,
            response.status_code,
            duration_ms,
        )
        return response

    app.include_router(router)
    return app


def _configure_logging(log_level: str) -> None:
    logging.basicConfig(
        level=getattr(logging, log_level.upper(), logging.INFO),
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )


app = create_app()
