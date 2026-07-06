from __future__ import annotations

import json
import subprocess
import threading
from typing import Any, IO

import httpx

PROTOCOL_VERSION = "2025-06-18"


class McpClientError(Exception):
    pass


class McpConnectionClosed(McpClientError):
    pass


class McpTimeout(McpClientError):
    pass


class _StdioTransport:
    def __init__(self, command: str, args: list[str], env: dict[str, str] | None = None,
                 connect_timeout: float = 15.0):
        combined_env: dict[str, str] = {}
        import os as _os
        combined_env.update(_os.environ)
        if env:
            combined_env.update(env)
        self._process = subprocess.Popen(
            [command, *args],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            env=combined_env,
            text=True,
            bufsize=1,
        )
        self._stdin: IO[str] = self._process.stdin  # type: ignore[assignment]
        self._stdout: IO[str] = self._process.stdout  # type: ignore[assignment]
        self._stderr: IO[str] | None = self._process.stderr
        self._connect_timeout = connect_timeout
        self._lock = threading.Lock()
        self._request_id = 0

    def send_request(self, method: str, params: dict[str, Any] | None = None,
                     timeout: float | None = None) -> dict[str, Any]:
        effective_timeout = timeout if timeout is not None else self._connect_timeout
        with self._lock:
            if self._process.poll() is not None:
                stderr = self._read_stderr()
                raise McpConnectionClosed(
                    f"Process exited with code {self._process.returncode}. stderr: {stderr}"
                )
            self._request_id += 1
            request = {
                "jsonrpc": "2.0",
                "id": self._request_id,
                "method": method,
                "params": params or {},
            }
            payload = json.dumps(request, ensure_ascii=False, separators=(",", ":"))
            try:
                self._stdin.write(payload + "\n")
                self._stdin.flush()
            except (BrokenPipeError, OSError) as exc:
                stderr = self._read_stderr()
                raise McpConnectionClosed(
                    f"Process closed before sending request: {exc}. stderr: {stderr}"
                ) from exc

            result_container: list[dict[str, Any] | None] = [None]
            error_container: list[Exception | None] = [None]
            done = threading.Event()

            def _read_response() -> None:
                try:
                    line = self._stdout.readline()
                    if not line:
                        stderr = self._read_stderr()
                        error_container[0] = McpConnectionClosed(
                            f"Process closed without response. stderr: {stderr}"
                        )
                        done.set()
                        return
                    result_container[0] = json.loads(line)
                except json.JSONDecodeError as exc:
                    stderr = self._read_stderr()
                    error_container[0] = McpClientError(f"Invalid JSON response: {exc}. stderr: {stderr}")
                except Exception as exc:
                    error_container[0] = McpClientError(f"Read error: {exc}")
                finally:
                    done.set()

            reader = threading.Thread(target=_read_response, daemon=True)
            reader.start()
            reader.join(timeout=effective_timeout)

            if not done.is_set():
                try:
                    self._process.kill()
                    self._process.wait(timeout=2)
                except (OSError, subprocess.TimeoutExpired):
                    pass
                raise McpTimeout(
                    f"No response within {effective_timeout:.0f}s timeout"
                )

            if error_container[0] is not None:
                raise error_container[0]

            return result_container[0]  # type: ignore[return-value]

    def close(self) -> None:
        try:
            self._stdin.close()
        except OSError:
            pass
        try:
            self._process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            self._process.kill()
            self._process.wait()

    def _read_stderr(self, lines: int = 20) -> str:
        if self._stderr is not None and not self._stderr.closed:
            try:
                import os as _os
                fd = self._stderr.fileno()
                _os.set_blocking(fd, False)
                collected = []
                for _ in range(lines):
                    line = self._stderr.readline()
                    if not line:
                        break
                    collected.append(line.rstrip("\n"))
                return "\n".join(collected)
            except (OSError, ValueError):
                return ""
        return ""


class _HttpTransport:
    def __init__(self, url: str, headers: dict[str, str] | None = None):
        self._url = url.rstrip("/")
        self._headers = headers or {}
        self._client = httpx.Client(timeout=httpx.Timeout(30.0))
        self._request_id = 0

    def send_request(self, method: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        self._request_id += 1
        request = {
            "jsonrpc": "2.0",
            "id": self._request_id,
            "method": method,
            "params": params or {},
        }
        try:
            resp = self._client.post(self._url, json=request, headers=self._headers)
            resp.raise_for_status()
            return resp.json()
        except httpx.HTTPStatusError as exc:
            response = exc.response
            failure_code = response.headers.get("x-do-failure-code")
            failure_msg = response.headers.get("x-do-failure-msg")
            upstream_status = response.headers.get("x-do-orig-status")
            detail_parts = [
                f"HTTP {response.status_code} {response.reason_phrase}",
                f"url={response.request.url}",
            ]
            if upstream_status:
                detail_parts.append(f"upstream_status={upstream_status}")
            if failure_code:
                detail_parts.append(f"failure_code={failure_code}")
            if failure_msg:
                detail_parts.append(f"failure_msg={failure_msg}")
            raise McpClientError("HTTP request failed: " + "; ".join(detail_parts)) from exc
        except (httpx.RequestError, json.JSONDecodeError) as exc:
            raise McpClientError(f"HTTP request failed: {exc}")

    def close(self) -> None:
        self._client.close()


class McpClient:
    def __init__(self, transport: _StdioTransport | _HttpTransport):
        self._transport = transport

    @staticmethod
    def stdio(command: str, args: list[str], env: dict[str, str] | None = None,
              connect_timeout: float = 15.0) -> McpClient:
        return McpClient(_StdioTransport(command, args, env, connect_timeout=connect_timeout))

    @staticmethod
    def http(url: str, headers: dict[str, str] | None = None) -> McpClient:
        return McpClient(_HttpTransport(url, headers))

    def initialize(self) -> dict[str, Any]:
        return self._transport.send_request("initialize", {
            "protocolVersion": PROTOCOL_VERSION,
            "capabilities": {},
            "clientInfo": {"name": "smart-mcp-control-plane", "version": "0.1.0"},
        })

    def list_tools(self) -> list[dict[str, Any]]:
        result = self._transport.send_request("tools/list")
        return result.get("result", {}).get("tools", [])

    def call_tool(self, name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
        result = self._transport.send_request("tools/call", {
            "name": name,
            "arguments": arguments or {},
        })
        if "error" in result:
            error = result.get("error") or {}
            code = error.get("code", "unknown") if isinstance(error, dict) else "unknown"
            message = error.get("message", "Unknown MCP error") if isinstance(error, dict) else "Unknown MCP error"
            raise McpClientError(f"MCP tool error {code}: {message}")
        return result.get("result", {})

    def close(self) -> None:
        self._transport.close()
