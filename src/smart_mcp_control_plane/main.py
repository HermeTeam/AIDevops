from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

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
    app.state.app_state = app_state
    mount_router(app, app_state)

    @app.on_event("startup")
    async def _startup_mongo() -> None:
        if app_state.mongo_repo is not None:
            await app_state.mongo_repo.connect()

    @app.on_event("shutdown")
    async def _shutdown_mongo() -> None:
        if app_state.mongo_repo is not None:
            await app_state.mongo_repo.close()

    return app


app = create_app()
