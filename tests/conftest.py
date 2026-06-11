from collections.abc import Iterator

from fastapi.testclient import TestClient
import pytest

from smart_mcp_control_plane.main import create_app
from smart_mcp_control_plane.services.bootstrap import build_app_state
from smart_mcp_control_plane.services.llm_client import StaticLLMClient


@pytest.fixture
def client() -> Iterator[TestClient]:
    app = create_app()
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def static_client() -> Iterator[TestClient]:
    app = create_app(app_state=build_app_state(llm_client=StaticLLMClient()))
    with TestClient(app) as test_client:
        yield test_client
