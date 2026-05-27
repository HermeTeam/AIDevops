from fastapi.testclient import TestClient
import pytest

from smart_mcp_control_plane.main import create_app


@pytest.fixture
def client() -> TestClient:
    app = create_app()
    return TestClient(app)
