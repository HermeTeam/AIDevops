from __future__ import annotations

import json
import re
from typing import Protocol

from pydantic import BaseModel, Field, ValidationError

from smart_mcp_control_plane.domain.models import PolicyMode, Tool
from smart_mcp_control_plane.services.errors import ServiceError, bad_request


class LLMUsage(BaseModel):
    input_tokens: int | None = None
    output_tokens: int | None = None
    total_tokens: int | None = None


class LLMToolContextResult(BaseModel):
    intent: str
    workload_type: str
    cloud_provider: str = ""
    provider_confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    provider_reasoning_summary: str = ""
    risk_mode: PolicyMode = PolicyMode.plan_only
    budget_limit_monthly: int | None = None
    selected_tool_names: list[str] = Field(default_factory=list)
    excluded_tool_names: list[str] = Field(default_factory=list)
    clarification_needed: bool = False
    clarification_questions: list[str] = Field(default_factory=list)
    confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    reasoning_summary: str = ""


class LLMToolContextResponse(BaseModel):
    result: LLMToolContextResult
    raw_response: str
    request_prompt: str
    usage: LLMUsage = Field(default_factory=LLMUsage)
    provider: str
    model: str
    latency_ms: int | None = None


class LLMClient(Protocol):
    provider: str
    model: str

    async def classify_tool_context(
        self,
        *,
        session_id: str,
        context_request_id: str,
        task_description: str,
        available_providers: list[dict[str, object]],
        available_tools: list[Tool],
    ) -> LLMToolContextResponse:
        ...


def build_tool_context_prompt(*, task_description: str, available_providers: list[dict[str, object]], available_tools: list[Tool]) -> str:
    safe_tools = [
        {
            "name": tool.name,
            "description": tool.description,
            "provider": tool.provider,
            "category": tool.category,
            "risk_level": tool.risk_level.value,
            "mutability": tool.mutability.value,
            "tags": tool.tags,
        }
        for tool in available_tools
    ]
    response_contract = {
        "intent": "architecture_planning | security_review | cost_estimate | cloud_inventory",
        "workload_type": "short workload type",
        "cloud_provider": "one of the available provider ids",
        "provider_confidence": 0.9,
        "provider_reasoning_summary": "Why this provider matches the request.",
        "risk_mode": "plan_only",
        "budget_limit_monthly": 300,
        "selected_tool_names": ["planning.generate_architecture"],
        "excluded_tool_names": [],
        "clarification_needed": False,
        "clarification_questions": [],
        "confidence": 0.8,
        "reasoning_summary": "Brief summary only. Do not include chain-of-thought.",
    }
    return (
        "You are SmartMCP Tool Capsule Planner. Return JSON only. "
        "You may suggest tools, but SmartMCP will enforce policy. Never suggest direct apply unless the user explicitly asks. "
        "Do not include secrets, credentials, or chain-of-thought. "
        "Choose cloud_provider only from the available providers list.\n\n"
        f"Task description:\n{task_description}\n\n"
        f"Available providers:\n{json.dumps(available_providers, ensure_ascii=False)}\n\n"
        f"Available tools:\n{json.dumps(safe_tools, ensure_ascii=False)}\n\n"
        f"Required JSON schema example:\n{json.dumps(response_contract, ensure_ascii=False)}"
    )


def parse_tool_context_response(raw_content: str) -> LLMToolContextResult:
    candidate = raw_content.strip()
    if candidate.startswith("```"):
        match = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", candidate, flags=re.DOTALL)
        if match:
            candidate = match.group(1)
    if not candidate.startswith("{"):
        match = re.search(r"\{.*\}", candidate, flags=re.DOTALL)
        if match:
            candidate = match.group(0)

    try:
        data = json.loads(candidate)
        return LLMToolContextResult.model_validate(data)
    except (json.JSONDecodeError, ValidationError, TypeError) as exc:
        raise bad_request("llm_invalid_response", "LLM response was not valid tool context JSON.") from exc


class StaticLLMClient:
    provider = "static"
    model = "static-rule-based"

    async def classify_tool_context(
        self,
        *,
        session_id: str,
        context_request_id: str,
        task_description: str,
        available_providers: list[dict[str, object]],
        available_tools: list[Tool],
    ) -> LLMToolContextResponse:
        prompt = build_tool_context_prompt(
            task_description=task_description,
            available_providers=available_providers,
            available_tools=available_tools,
        )
        selected = [tool.name for tool in available_tools if tool.category in {"planning", "iac", "cost", "security"}]
        explicit_provider = next(
            (str(provider["provider_id"]) for provider in available_providers if str(provider["provider_id"]).replace("-", " ").lower() in task_description.lower()),
            None,
        )
        default_provider = explicit_provider or (str(available_providers[0]["provider_id"]) if available_providers else "")
        result = LLMToolContextResult(
            intent="architecture_planning",
            workload_type="saas_web_app",
            cloud_provider=default_provider,
            provider_confidence=0.65 if explicit_provider else 0.4,
            provider_reasoning_summary="Static fallback selected the first matching available provider.",
            risk_mode=PolicyMode.plan_only,
            selected_tool_names=selected,
            confidence=0.5,
            reasoning_summary="Static fallback selected planning-safe tools.",
        )
        return LLMToolContextResponse(
            result=result,
            raw_response=result.model_dump_json(),
            request_prompt=prompt,
            usage=LLMUsage(input_tokens=0, output_tokens=0, total_tokens=0),
            provider=self.provider,
            model=self.model,
            latency_ms=0,
        )


def llm_unavailable(message: str = "LLM provider is unavailable.") -> ServiceError:
    return ServiceError("llm_unavailable", message, 503)
