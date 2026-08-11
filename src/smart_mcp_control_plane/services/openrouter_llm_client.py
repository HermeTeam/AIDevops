from __future__ import annotations

import logging
import time
from typing import Any

import httpx

from smart_mcp_control_plane.config import Settings
from smart_mcp_control_plane.domain.models import Tool
from smart_mcp_control_plane.security import redact_string
from smart_mcp_control_plane.services.llm_client import (
    LLMDangerousToolAccessResponse,
    StaticLLMClient,
    LLMToolContextResponse,
    LLMUsage,
    build_dangerous_tool_access_prompt,
    build_tool_context_prompt,
    llm_unavailable,
    parse_dangerous_tool_access_response,
    parse_tool_context_response,
)


logger = logging.getLogger(__name__)


class OpenRouterLLMClient:
    provider = "openrouter"

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.model = settings.llm_model
        self._static_fallback = StaticLLMClient()

    def _log_llm_request(self, *, session_id: str, context_request_id: str, payload: dict[str, Any], available_providers: list[dict[str, object]], available_tools: list[Tool]) -> None:
        if not self.settings.llm_request_logging_enabled:
            return
        logger.info(
            "LLM request: provider=%s model=%s session_id=%s context_request_id=%s endpoint=%s temperature=%s max_tokens=%s provider_ids=%s tool_names=%s message_count=%s payload_chars=%s",
            self.provider,
            self.model,
            session_id,
            context_request_id,
            f"{self.settings.openrouter_base_url.rstrip('/')}/chat/completions",
            self.settings.llm_temperature,
            self.settings.llm_max_tokens,
            [str(provider.get("provider_id", "")) for provider in available_providers],
            [tool.name for tool in available_tools],
            len(payload.get("messages", [])),
            len(redact_string(str(payload))),
        )

    def _log_llm_response(self, *, session_id: str, context_request_id: str, latency_ms: int, response: httpx.Response) -> None:
        if not self.settings.llm_request_logging_enabled:
            return
        logger.info(
            "LLM response: provider=%s model=%s session_id=%s context_request_id=%s status_code=%s latency_ms=%s response_chars=%s",
            self.provider,
            self.model,
            session_id,
            context_request_id,
            response.status_code,
            latency_ms,
            len(redact_string(response.text)),
        )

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
            logger.warning(
                "OpenRouter API key is not configured; falling back to static plan-only context classification: session_id=%s context_request_id=%s",
                session_id,
                context_request_id,
            )
            return await self._static_fallback.classify_tool_context(
                session_id=session_id,
                context_request_id=context_request_id,
                task_description=task_description,
                available_providers=available_providers,
                available_tools=available_tools,
            )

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
        self._log_llm_request(
            session_id=session_id,
            context_request_id=context_request_id,
            payload=payload,
            available_providers=available_providers,
            available_tools=available_tools,
        )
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
                latency_ms = int((time.perf_counter() - started) * 1000)
                self._log_llm_response(
                    session_id=session_id,
                    context_request_id=context_request_id,
                    latency_ms=latency_ms,
                    response=response,
                )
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

    async def classify_dangerous_tool_access(
        self,
        *,
        session_id: str,
        context_request_id: str,
        task_description: str,
        requested_tool_names: list[str],
        user_response: str,
    ) -> LLMDangerousToolAccessResponse:
        if not self.settings.openrouter_api_key.strip():
            logger.warning(
                "OpenRouter API key is not configured; falling back to static dangerous tool access classification: session_id=%s context_request_id=%s",
                session_id,
                context_request_id,
            )
            return await self._static_fallback.classify_dangerous_tool_access(
                session_id=session_id,
                context_request_id=context_request_id,
                task_description=task_description,
                requested_tool_names=requested_tool_names,
                user_response=user_response,
            )

        prompt = build_dangerous_tool_access_prompt(
            task_description=task_description,
            requested_tool_names=requested_tool_names,
            user_response=user_response,
        )
        payload: dict[str, Any] = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": "Return JSON only for SmartMCP dangerous tool access verification."},
                {"role": "user", "content": prompt},
            ],
            "temperature": 0,
            "max_tokens": min(self.settings.llm_max_tokens, 512),
            "response_format": {"type": "json_object"},
        }
        self._log_llm_request(
            session_id=session_id,
            context_request_id=context_request_id,
            payload=payload,
            available_providers=[],
            available_tools=[],
        )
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
                latency_ms = int((time.perf_counter() - started) * 1000)
                self._log_llm_response(
                    session_id=session_id,
                    context_request_id=context_request_id,
                    latency_ms=latency_ms,
                    response=response,
                )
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
        result = parse_dangerous_tool_access_response(raw_content)
        return LLMDangerousToolAccessResponse(
            result=result,
            raw_response=raw_content,
            request_prompt=prompt,
            usage=usage,
            provider=self.provider,
            model=self.model,
            latency_ms=latency_ms,
        )
