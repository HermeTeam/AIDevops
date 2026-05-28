from __future__ import annotations

import asyncio
import json

from starlette.responses import StreamingResponse

from smart_mcp_control_plane.domain.conversation import (
    ContentPartType,
    ConversationMessage,
    ConversationThread,
    MessageContentPart,
    MessageRole,
    StreamEvent,
    StreamEventType,
)
from smart_mcp_control_plane.domain.models import (
    ArtifactBundle,
    ToolCapsule,
    ToolOutput,
)
from smart_mcp_control_plane.services.conversation_repo import InMemoryConversationRepo
from smart_mcp_control_plane.services.control_plane import ControlPlaneService


class StreamingChatService:
    def __init__(
        self,
        *,
        conversation_repo: InMemoryConversationRepo,
        control_plane: ControlPlaneService,
    ) -> None:
        self.conversation_repo = conversation_repo
        self.control_plane = control_plane

    async def stream_chat(
        self,
        prompt: str,
        session_id: str,
        thread_id: str | None,
    ) -> StreamingResponse:
        thread = await self._resolve_thread(prompt=prompt, thread_id=thread_id)
        user_message = self._store_user_message(thread_id=thread.id, prompt=prompt)

        async def event_generator():
            yield self._sse_line(
                StreamEvent(type=StreamEventType.text_delta, data="Classifying intent...")
            )

            try:
                await asyncio.sleep(0.08)
                capsule, artifact = self.control_plane.plan(prompt=prompt, session_id=session_id)

                self._link_artifact_to_thread(thread, capsule, artifact)

                yield self._sse_line(
                    StreamEvent(
                        type=StreamEventType.text_delta,
                        data=f"{capsule.intent.intent} — {capsule.intent.workload_type}",
                    )
                )

                yield self._sse_line(
                    StreamEvent(
                        type=StreamEventType.text_delta,
                        message_id=user_message.id,
                        data=f"\nPlan-only Tool Capsule created. {len(capsule.selected_tool_ids)} tools exposed, {len(capsule.hidden_tools)} hidden by policy.",
                    )
                )
                await asyncio.sleep(0.04)

                yield self._sse_line(
                    StreamEvent(
                        type=StreamEventType.capsule_ref,
                        capsule_id=capsule.id,
                        message_id=user_message.id,
                    )
                )
                await asyncio.sleep(0.04)

                yield self._sse_line(
                    StreamEvent(
                        type=StreamEventType.text_delta,
                        data=f"\n{capsule.intent.workload_type} topology selected.",
                    )
                )
                yield self._sse_line(
                    StreamEvent(
                        type=StreamEventType.text_delta,
                        data=f"\n{artifact.adr_summary[:240]}...",
                    )
                )
                await asyncio.sleep(0.04)

                yield self._sse_line(
                    StreamEvent(
                        type=StreamEventType.artifact_ref,
                        artifact_id=artifact.id,
                    )
                )
                await asyncio.sleep(0.04)

                cost_block = (
                    f"\nEstimated monthly cost: ${artifact.cost_estimate.monthly_estimate_low:.0f}"
                    f"–${artifact.cost_estimate.monthly_estimate_high:.0f}. "
                    f"Within budget: {artifact.cost_estimate.within_budget if artifact.cost_estimate.within_budget is not None else 'unset'}."
                )
                yield self._sse_line(StreamEvent(type=StreamEventType.text_delta, data=cost_block))
                await asyncio.sleep(0.04)

                security_block = (
                    f"\nSecurity findings: {len(artifact.security_findings)} issue(s) "
                    f"with severity up to {max((f.severity for f in artifact.security_findings), default='none')}."
                )
                yield self._sse_line(StreamEvent(type=StreamEventType.text_delta, data=security_block))
                await asyncio.sleep(0.04)

                for tool_id in capsule.selected_tool_ids[:3]:
                    tool = self.control_plane.store.tool_registry.get(tool_id)
                    if tool is None:
                        continue
                    yield self._sse_line(
                        StreamEvent(
                            type=StreamEventType.tool_call_start,
                            tool_name=tool.name,
                            data=json.dumps({"tool_name": tool.name, "category": tool.category}),
                        )
                    )
                    try:
                        tool_output = self.control_plane.call_tool(
                            capsule_id=capsule.id,
                            tool_name=tool.name,
                            arguments={},
                        )
                        yield self._sse_line(
                            StreamEvent(
                                type=StreamEventType.tool_result,
                                tool_name=tool.name,
                                tool_output=tool_output.model_dump(mode="json"),
                                data=tool_output.summary,
                            )
                        )
                        self._store_tool_message(
                            thread_id=thread.id,
                            tool_name=tool.name,
                            tool_output=tool_output,
                        )
                    except Exception:
                        pass
                    await asyncio.sleep(0.04)

                assistant_parts = self._build_assistant_parts(capsule, artifact)
                self._store_assistant_message(thread_id=thread.id, parts=assistant_parts)

                yield self._sse_line(
                    StreamEvent(
                        type=StreamEventType.done,
                        thread_id=thread.id,
                        capsule_id=capsule.id,
                        artifact_id=artifact.id,
                    )
                )
            except Exception as exc:
                yield self._sse_line(
                    StreamEvent(
                        type=StreamEventType.error,
                        error_reason="planning_error",
                        error_message=str(exc),
                    )
                )

        return StreamingResponse(
            event_generator(),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "Connection": "keep-alive",
                "X-Accel-Buffering": "no",
            },
        )

    async def _resolve_thread(self, *, prompt: str, thread_id: str | None) -> ConversationThread:
        if thread_id:
            existing = self.conversation_repo.get_thread(thread_id)
            if existing and not existing.archived:
                return existing

        thread = ConversationThread(
            workspace_id=self.control_plane.default_workspace_id,
            organization_id=self.control_plane.default_organization_id,
            user_id=self.control_plane.default_user_id,
            agent_id=self.control_plane.default_agent_id,
            title=prompt[:80].strip(),
        )
        self.conversation_repo.create_thread(thread)
        return thread

    def _store_user_message(self, *, thread_id: str, prompt: str) -> ConversationMessage:
        message = ConversationMessage(
            thread_id=thread_id,
            role=MessageRole.user,
            content_parts=[MessageContentPart(type=ContentPartType.text, text=prompt)],
        )
        self.conversation_repo.add_message(message)
        return message

    def _store_assistant_message(self, *, thread_id: str, parts: list[MessageContentPart]) -> ConversationMessage:
        message = ConversationMessage(
            thread_id=thread_id,
            role=MessageRole.assistant,
            content_parts=parts,
        )
        self.conversation_repo.add_message(message)
        return message

    def _store_tool_message(self, *, thread_id: str, tool_name: str, tool_output: ToolOutput) -> ConversationMessage:
        message = ConversationMessage(
            thread_id=thread_id,
            role=MessageRole.tool,
            content_parts=[
                MessageContentPart(
                    type=ContentPartType.tool_result,
                    tool_name=tool_name,
                    tool_status=tool_output.status,
                    tool_summary=tool_output.summary,
                )
            ],
        )
        self.conversation_repo.add_message(message)
        return message

    def _link_artifact_to_thread(self, thread: ConversationThread, capsule: ToolCapsule, artifact: ArtifactBundle) -> None:
        if capsule.id not in thread.capsule_ids:
            thread.capsule_ids.append(capsule.id)
        if artifact.id not in thread.artifact_ids:
            thread.artifact_ids.append(artifact.id)

    def _build_assistant_parts(self, capsule: ToolCapsule, artifact: ArtifactBundle) -> list[MessageContentPart]:
        parts: list[MessageContentPart] = []
        parts.append(MessageContentPart(type=ContentPartType.text, text=artifact.adr_summary))
        parts.append(
            MessageContentPart(
                type=ContentPartType.capsule_ref,
                capsule_id=capsule.id,
                text=f"Tool Capsule ({len(capsule.selected_tool_ids)} tools)",
            )
        )
        parts.append(
            MessageContentPart(
                type=ContentPartType.artifact_ref,
                artifact_id=artifact.id,
                text=f"Artifact ({artifact.workload_type})",
            )
        )
        return parts

    @staticmethod
    def _sse_line(event: StreamEvent) -> str:
        payload = event.model_dump(mode="json", exclude_none=True)
        return f"data: {json.dumps(payload)}\n\n"
