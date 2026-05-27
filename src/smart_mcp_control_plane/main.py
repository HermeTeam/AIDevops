from fastapi import FastAPI

from smart_mcp_control_plane.api.router import mount_router
from smart_mcp_control_plane.config import settings
from smart_mcp_control_plane.services.bootstrap import build_app_state


def create_app() -> FastAPI:
    app = FastAPI(title=settings.app_name, version="0.1.0")
    app_state = build_app_state()
    app.state.app_state = app_state
    mount_router(app, app_state)
    return app


app = create_app()
