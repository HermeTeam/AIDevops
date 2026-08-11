import asyncio
import logging
import sys

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from smart_mcp_control_plane.api.mcp_http_handler import McpHttpHandler
from smart_mcp_control_plane.api.router import mount_router
from smart_mcp_control_plane.config import settings
from smart_mcp_control_plane.services.bootstrap import AppState, build_app_state


def _parse_cors_origins(raw_origins: str) -> list[str]:
    origins = [origin.strip() for origin in raw_origins.split(",") if origin.strip()]
    if not origins:
        return []
    if "*" in origins and settings.cors_allow_credentials:
        raise RuntimeError("Unsafe CORS configuration: wildcard origins cannot be used when credentials are enabled.")
    return origins


def configure_logging() -> None:
    level_name = settings.log_level.upper()
    level = getattr(logging, level_name, logging.INFO)
    root_logger = logging.getLogger()
    package_logger = logging.getLogger("smart_mcp_control_plane")

    if not root_logger.handlers:
        logging.basicConfig(
            level=level,
            format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
            stream=sys.stdout,
        )
    else:
        root_logger.setLevel(level)

    package_logger.setLevel(level)
    package_logger.propagate = True


def create_app(app_state: AppState | None = None) -> FastAPI:
    configure_logging()
    app = FastAPI(title=settings.app_name, version="0.1.0")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=_parse_cors_origins(settings.cors_allowed_origins),
        allow_credentials=settings.cors_allow_credentials,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app_state = app_state or build_app_state()
    mcp_http_handler = McpHttpHandler(
        orchestrator=app_state.tool_context_orchestrator,
        store=app_state.service.store,
        service=app_state.service,
    )
    app.state.app_state = app_state
    app.state.mcp_http_handler = mcp_http_handler
    mount_router(app, app_state, mcp_http_handler)

    @app.on_event("startup")
    async def _startup_mongo() -> None:
        if app_state.mongo_repo is not None:
            await app_state.mongo_repo.connect()
        app.state._mcp_cleanup_task = asyncio.create_task(_periodic_mcp_cleanup())

    async def _periodic_mcp_cleanup() -> None:
        while True:
            await asyncio.sleep(300)
            await mcp_http_handler.cleanup_expired_sessions()

    @app.on_event("shutdown")
    async def _shutdown_mongo() -> None:
        cleanup_task = getattr(app.state, "_mcp_cleanup_task", None)
        if cleanup_task is not None:
            cleanup_task.cancel()
            try:
                await cleanup_task
            except asyncio.CancelledError:
                pass
        if app_state.mongo_repo is not None:
            await app_state.mongo_repo.close()

    return app


app = create_app()
