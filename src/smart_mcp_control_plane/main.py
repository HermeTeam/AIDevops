import asyncio

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from smart_mcp_control_plane.api.mcp_http_handler import McpHttpHandler
from smart_mcp_control_plane.api.router import mount_router
from smart_mcp_control_plane.config import settings
from smart_mcp_control_plane.services.bootstrap import AppState, build_app_state


def create_app(app_state: AppState | None = None) -> FastAPI:
    app = FastAPI(title=settings.app_name, version="0.1.0")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["http://127.0.0.1:5173", "http://localhost:5173"],
        allow_credentials=True,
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
