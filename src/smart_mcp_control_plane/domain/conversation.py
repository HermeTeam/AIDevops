from __future__ import annotations

from datetime import UTC, datetime
from enum import Enum
from typing import Any
from uuid import uuid4

from pydantic import BaseModel, Field


def utc_now() -> datetime:
    return datetime.now(UTC)


class MessageRole(str, Enum):
    user = "user"
    assistant = "assistant"
    tool = "tool"


class ContentPartType(str, Enum):
    text = "text"
    tool_call = "tool_call"
    tool_result = "tool_result"
    capsule_ref = "capsule_ref"
    artifact_ref = "artifact_ref"


class StreamEventType(str, Enum):
    text_delta = "text_delta"
    tool_call_start = "tool_call_start"
    tool_result = "tool_result"
    capsule_ref = "capsule_ref"
    artifact_ref = "artifact_ref"
    done = "done"
    error = "error"


class MessageContentPart(BaseModel):
    type: ContentPartType
    text: str | None = None
    tool_name: str | None = None
    tool_args: dict[str, Any] | None = None
    tool_status: str | None = None
    tool_summary: str | None = None
    capsule_id: str | None = None
    artifact_id: str | None = None
    audit_event_id: str | None = None


class ConversationMessage(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid4()))
    thread_id: str
    role: MessageRole
    content_parts: list[MessageContentPart] = Field(default_factory=list)
    created_at: datetime = Field(default_factory=utc_now)


class ConversationThread(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid4()))
    workspace_id: str
    organization_id: str
    user_id: str
    agent_id: str
    title: str = "New planning run"
    status: str = "active"
    capsule_ids: list[str] = Field(default_factory=list)
    artifact_ids: list[str] = Field(default_factory=list)
    archived: bool = False
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)


class StreamEvent(BaseModel):
    type: StreamEventType
    data: str | None = None
    tool_name: str | None = None
    capsule_id: str | None = None
    artifact_id: str | None = None
    message_id: str | None = None
    tool_output: dict[str, Any] | None = None
    error_reason: str | None = None
    error_message: str | None = None
    thread_id: str | None = None
