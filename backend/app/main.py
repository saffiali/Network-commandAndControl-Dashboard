"""FastAPI application entrypoint, lifespan background workers, and static SPA hosting."""

from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager, suppress
from pathlib import Path
from typing import AsyncIterator

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app.api.deps import build_container
from app.api.routes_auth import router as auth_router
from app.api.routes_devices import router as devices_router
from app.api.routes_overview import router as overview_router
from app.api.routes_policies import router as policies_router
from app.api.routes_queries import router as queries_router
from app.core.config import Settings, get_settings
from app.core.logging import configure_logging, get_logger
from app.pihole.exceptions import PiHoleError


logger = get_logger("app.main")


async def _timed_pause_worker(app: FastAPI, interval_seconds: int) -> None:
    """Periodically lift expired timed internet pauses in a background thread."""
    while True:
        await asyncio.sleep(max(5, interval_seconds))
        try:
            resumed = await asyncio.to_thread(
                app.state.container.policy_engine.process_expired_pauses
            )
            if resumed:
                logger.info(
                    "Auto-resumed expired device internet pauses",
                    extra={"context": {"resumed_devices": resumed}},
                )
        except Exception as exc:  # noqa: BLE001
            logger.warning(
                "Timed pause background check encountered an error",
                extra={"context": {"error": str(exc)}},
            )


def create_app(custom_settings: Settings | None = None) -> FastAPI:
    """Application factory supporting isolated settings for unit/integration tests."""
    settings = custom_settings or get_settings()
    configure_logging(settings.log_level)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        container = build_container(settings)
        app.state.container = container
        logger.info(
            "Starting Network Command & Parental Control backend",
            extra={
                "context": {
                    "pihole_base_url": container.pihole.base_url,
                    "sqlite_path": str(settings.sqlite_path),
                }
            },
        )
        worker_task = asyncio.create_task(
            _timed_pause_worker(app, settings.pause_worker_interval_seconds)
        )
        try:
            yield
        finally:
            worker_task.cancel()
            with suppress(asyncio.CancelledError):
                await worker_task
            await asyncio.to_thread(container.pihole.logout)

    app = FastAPI(
        title=settings.app_name,
        version="1.0.0",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_origin_regex=r"^https?://(localhost|127\.0\.0\.1|192\.168\.\d+\.\d+|10\.\d+\.\d+\.\d+|[\w-]+\.local)(:\d+)?$",
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.exception_handler(PiHoleError)
    async def handle_pihole_error(_request: Request, exc: PiHoleError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content={"detail": exc.message, "error_type": exc.__class__.__name__},
        )

    @app.exception_handler(ValueError)
    async def handle_value_error(_request: Request, exc: ValueError) -> JSONResponse:
        return JSONResponse(
            status_code=400,
            content={"detail": str(exc), "error_type": "ValidationError"},
        )

    @app.get("/api/v1/health", tags=["health"])
    def healthcheck() -> dict[str, str]:
        return {"status": "ok", "service": "network-c2-dashboard"}

    app.include_router(auth_router)
    app.include_router(overview_router)
    app.include_router(devices_router)
    app.include_router(policies_router)
    app.include_router(queries_router)

    dist_dir: Path = settings.frontend_dist_dir
    if dist_dir.exists() and (dist_dir / "index.html").exists():
        assets_dir = dist_dir / "assets"
        if assets_dir.exists():
            app.mount(
                "/assets",
                StaticFiles(directory=str(assets_dir)),
                name="frontend-assets",
            )

        @app.get("/{full_path:path}", include_in_schema=False)
        def serve_spa(full_path: str) -> FileResponse:
            candidate = (dist_dir / full_path).resolve()
            if full_path and candidate.is_file() and str(candidate).startswith(str(dist_dir.resolve())):
                return FileResponse(str(candidate))
            return FileResponse(str(dist_dir / "index.html"))

    return app


app = create_app()
