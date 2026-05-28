from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime

from smart_mcp_control_plane.domain.conversation import ConversationMessage, ConversationThread


@dataclass
class InMemoryConversationRepo:
    threads: dict[str, ConversationThread] = field(default_factory=dict)
    messages: dict[str, ConversationMessage] = field(default_factory=dict)

    def create_thread(self, thread: ConversationThread) -> ConversationThread:
        self.threads[thread.id] = thread
        return thread

    def get_thread(self, thread_id: str) -> ConversationThread | None:
        return self.threads.get(thread_id)

    def list_threads(self, workspace_id: str) -> list[ConversationThread]:
        return sorted(
            [
                thread
                for thread in self.threads.values()
                if thread.workspace_id == workspace_id
            ],
            key=lambda t: t.updated_at,
            reverse=True,
        )

    def update_thread(self, thread_id: str, updates: dict) -> ConversationThread | None:
        thread = self.threads.get(thread_id)
        if thread is None:
            return None
        for key, value in updates.items():
            if hasattr(thread, key):
                object.__setattr__(thread, key, value)
        object.__setattr__(thread, "updated_at", datetime.now(UTC))
        self.threads[thread_id] = thread
        return thread

    def delete_thread(self, thread_id: str) -> bool:
        if thread_id not in self.threads:
            return False
        self.threads[thread_id].archived = True
        self.threads[thread_id].updated_at = datetime.now(UTC)
        return True

    def add_message(self, message: ConversationMessage) -> ConversationMessage:
        self.messages[message.id] = message
        return message

    def list_messages(self, thread_id: str) -> list[ConversationMessage]:
        return sorted(
            [
                msg
                for msg in self.messages.values()
                if msg.thread_id == thread_id
            ],
            key=lambda m: m.created_at,
        )

    def get_message(self, message_id: str) -> ConversationMessage | None:
        return self.messages.get(message_id)

    def delete_message(self, message_id: str) -> bool:
        if message_id not in self.messages:
            return False
        del self.messages[message_id]
        return True
