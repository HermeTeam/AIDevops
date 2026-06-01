from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[1]
HARNESS = ROOT / "tests" / "fixtures" / "smart_mcp_inspector_stdio_server.py"


pytestmark = pytest.mark.inspector


def _strip_ansi(text: str) -> str:
    return re.sub(r"\x1b\[[0-9;]*m", "", text)


def _run_inspector(method: str, *args: str) -> subprocess.CompletedProcess[str]:
    if os.environ.get("SMART_MCP_RUN_INSPECTOR_TESTS") != "1":
        pytest.skip("Set SMART_MCP_RUN_INSPECTOR_TESTS=1 to run MCP Inspector CLI integration tests.")
    if shutil.which("npx") is None:
        pytest.skip("npx is required to run MCP Inspector CLI integration tests.")

    env = os.environ.copy()
    env["PYTHONPATH"] = f"{ROOT / 'src'}{os.pathsep}{env.get('PYTHONPATH', '')}"
    env.setdefault("SMART_MCP_LLM_PROVIDER", "static")
    env.setdefault("SMART_MCP_USE_MONGODB", "false")

    return subprocess.run(
        [
            "npx",
            "-y",
            "@modelcontextprotocol/inspector",
            "--cli",
            sys.executable,
            str(HARNESS),
            "--method",
            method,
            *args,
        ],
        cwd=ROOT,
        env=env,
        text=True,
        capture_output=True,
        timeout=60,
        check=False,
    )


def _combined_output(result: subprocess.CompletedProcess[str]) -> str:
    return _strip_ansi(f"{result.stdout}\n{result.stderr}")


def test_inspector_cli_lists_policy_filtered_tools() -> None:
    result = _run_inspector("tools/list")
    output = _combined_output(result)

    assert result.returncode == 0, output
    assert "planning.generate_architecture" in output
    assert "iac.generate_terraform" in output
    assert "cost.estimate_monthly" in output
    assert "security.review_plan" in output
    assert "aws.apply_terraform" not in output
    assert "aws.delete_resource" not in output


def test_inspector_cli_calls_allowed_tool_and_returns_structured_output() -> None:
    result = _run_inspector("tools/call", "--tool-name", "cost.estimate_monthly")
    output = _combined_output(result)

    assert result.returncode == 0, output
    assert "Generated monthly cost estimate" in output
    assert "estimate_only" in output
    assert "policy_decision" in output
    assert "allowed" in output


def test_inspector_cli_surfaces_hidden_tool_policy_error() -> None:
    result = _run_inspector("tools/call", "--tool-name", "aws.apply_terraform")
    output = _combined_output(result)

    assert "hidden_tool" in output
    assert "Tool is hidden by policy for this capsule" in output
