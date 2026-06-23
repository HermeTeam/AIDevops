from __future__ import annotations

import time
from typing import Any

import httpx

from smart_mcp_control_plane.config import Settings
from smart_mcp_control_plane.domain.models import Tool
from smart_mcp_control_plane.services.llm_client import (
    LLMToolContextResponse,
    LLMUsage,
    build_tool_context_prompt,
    llm_unavailable,
    parse_tool_context_response,
)


class OpenRouterLLMClient:
    provider = "openrouter"

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.model = settings.llm_model

    async def classify_tool_context(
        self,
        *,
        session_id: str,
        context_request_id: str,
        task_description: str,
        available_providers: list[dict[str, object]],
        available_tools: list[Tool],
    ) -> LLMToolContextResponse:
        if not self.settings.openrouter_api_key.strip():
            raise llm_unavailable("OpenRouter API key is not configured.")

        prompt = build_tool_context_prompt(
            task_description=task_description,
            available_providers=available_providers,
            available_tools=available_tools,
        )
        payload: dict[str, Any] = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": "Return JSON only for SmartMCP tool context classification."},
                {"role": "user", "content": prompt},
            ],
            "temperature": self.settings.llm_temperature,
            "max_tokens": self.settings.llm_max_tokens,
            "response_format": {"type": "json_object"},
        }
        headers = {
            "Authorization": f"Bearer {self.settings.openrouter_api_key}",
            "Content-Type": "application/json",
        }
        started = time.perf_counter()
        try:
            async with httpx.AsyncClient(timeout=self.settings.llm_timeout_seconds) as client:
                response = await client.post(
                    f"{self.settings.openrouter_base_url.rstrip('/')}/chat/completions",
                    json=payload,
                    headers=headers,
                )
                response.raise_for_status()
                data = response.json()
        except httpx.HTTPError as exc:
            raise llm_unavailable("OpenRouter request failed.") from exc

        latency_ms = int((time.perf_counter() - started) * 1000)
        raw_content = data.get("choices", [{}])[0].get("message", {}).get("content", "")
        usage_data = data.get("usage", {})
        usage = LLMUsage(
            input_tokens=usage_data.get("prompt_tokens"),
            output_tokens=usage_data.get("completion_tokens"),
            total_tokens=usage_data.get("total_tokens"),
        )
        result = parse_tool_context_response(raw_content)
        return LLMToolContextResponse(
            result=result,
            raw_response=raw_content,
            request_prompt=prompt,
            usage=usage,
            provider=self.provider,
            model=self.model,
            latency_ms=latency_ms,
        )
