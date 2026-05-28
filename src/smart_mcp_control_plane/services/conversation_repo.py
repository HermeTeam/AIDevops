from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import UTC, datetime

from smart_mcp_control_plane.domain.conversation import ConversationMessage, ConversationThread


class ConversationRepo(ABC):
    @abstractmethod
    async def create_thread(self, thread: ConversationThread) -> ConversationThread: ...

    @abstractmethod
    async def get_thread(self, thread_id: str) -> ConversationThread | None: ...

    @abstractmethod
    async def list_threads(self, workspace_id: str) -> list[ConversationThread]: ...

    @abstractmethod
    async def update_thread(self, thread_id: str, updates: dict) -> ConversationThread | None: ...

    @abstractmethod
    async def delete_thread(self, thread_id: str) -> bool: ...

    @abstractmethod
    async def add_message(self, message: ConversationMessage) -> ConversationMessage: ...

    @abstractmethod
    async def list_messages(self, thread_id: str) -> list[ConversationMessage]: ...

    @abstractmethod
    async def get_message(self, message_id: str) -> ConversationMessage | None: ...

    @abstractmethod
    async def delete_message(self, message_id: str) -> bool: ...

    @abstractmethod
    async def connect(self) -> None: ...

    @abstractmethod
    async def close(self) -> None: ...


@dataclass
class InMemoryConversationRepo(ConversationRepo):
    threads: dict[str, ConversationThread] = field(default_factory=dict)
    messages: dict[str, ConversationMessage] = field(default_factory=dict)

    async def connect(self) -> None:
        return None

    async def close(self) -> None:
        return None

    async def create_thread(self, thread: ConversationThread) -> ConversationThread:
        self.threads[thread.id] = thread
        return thread

    async def get_thread(self, thread_id: str) -> ConversationThread | None:
        return self.threads.get(thread_id)

    async def list_threads(self, workspace_id: str) -> list[ConversationThread]:
        return sorted(
            [thread for thread in self.threads.values() if thread.workspace_id == workspace_id],
            key=lambda t: t.updated_at,
            reverse=True,
        )

    async def update_thread(self, thread_id: str, updates: dict) -> ConversationThread | None:
        thread = self.threads.get(thread_id)
        if thread is None:
            return None
        for key, value in updates.items():
            if hasattr(thread, key):
                object.__setattr__(thread, key, value)
        object.__setattr__(thread, "updated_at", datetime.now(UTC))
        self.threads[thread_id] = thread
        return thread

    async def delete_thread(self, thread_id: str) -> bool:
        if thread_id not in self.threads:
            return False
        self.threads[thread_id].archived = True
        self.threads[thread_id].updated_at = datetime.now(UTC)
        return True

    async def add_message(self, message: ConversationMessage) -> ConversationMessage:
        self.messages[message.id] = message
        return message

    async def list_messages(self, thread_id: str) -> list[ConversationMessage]:
        return sorted(
            [msg for msg in self.messages.values() if msg.thread_id == thread_id],
            key=lambda m: m.created_at,
        )

    async def get_message(self, message_id: str) -> ConversationMessage | None:
        return self.messages.get(message_id)

    async def delete_message(self, message_id: str) -> bool:
        if message_id not in self.messages:
            return False
        del self.messages[message_id]
        return True
