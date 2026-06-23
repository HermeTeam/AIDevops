from pathlib import Path

from smart_mcp_control_plane.services.catalog_loader import get_catalog_root, load_catalog


def test_catalog_root_resolves_to_workspace_catalog():
    root = get_catalog_root()

    assert root.exists()
    assert (root / "aws" / "servers.json").exists()


def test_load_catalog_supports_digital_ocean_provider():
    servers = load_catalog(provider="digital-ocean")

    assert servers
    assert all(server.provider == "digital-ocean" for server in servers)
