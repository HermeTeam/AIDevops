from __future__ import annotations

from datetime import UTC, datetime

from motor.motor_asyncio import AsyncIOMotorClient, AsyncIOMotorCollection, AsyncIOMotorDatabase

from smart_mcp_control_plane.config import settings
from smart_mcp_control_plane.domain.conversation import (
    ConversationMessage,
    ConversationThread,
)
from smart_mcp_control_plane.services.conversation_repo import ConversationRepo


class MongoConversationRepo(ConversationRepo):
    def __init__(self, uri: str | None = None, database_name: str | None = None) -> None:
        self._uri = uri or settings.mongodb_uri
        self._database_name = database_name or settings.mongodb_database
        self._client: AsyncIOMotorClient | None = None
        self._db: AsyncIOMotorDatabase | None = None
        self._threads: AsyncIOMotorCollection | None = None
        self._messages: AsyncIOMotorCollection | None = None

    async def connect(self) -> None:
        self._client = AsyncIOMotorClient(self._uri)
        self._db = self._client[self._database_name]
        self._threads = self._db["conversation_threads"]
        self._messages = self._db["conversation_messages"]
        await self._ensure_indexes()

    async def close(self) -> None:
        if self._client:
            self._client.close()
            self._client = None
            self._db = None
            self._threads = None
            self._messages = None

    async def _ensure_indexes(self) -> None:
        await self._threads.create_index("workspace_id", name="idx_threads_workspace")
        await self._threads.create_index("updated_at", name="idx_threads_updated")
        await self._threads.create_index([("workspace_id", 1), ("updated_at", -1)], name="idx_threads_workspace_updated")
        await self._messages.create_index("thread_id", name="idx_messages_thread")
        await self._messages.create_index([("thread_id", 1), ("created_at", 1)], name="idx_messages_thread_created")

    @property
    def _tc(self) -> AsyncIOMotorCollection:
        if self._threads is None:
            raise RuntimeError("MongoConversationRepo not connected. Call connect() first.")
        return self._threads

    @property
    def _mc(self) -> AsyncIOMotorCollection:
        if self._messages is None:
            raise RuntimeError("MongoConversationRepo not connected. Call connect() first.")
        return self._messages

    async def create_thread(self, thread: ConversationThread) -> ConversationThread:
        doc = _thread_to_doc(thread)
        await self._tc.insert_one(doc)
        return thread

    async def get_thread(self, thread_id: str) -> ConversationThread | None:
        doc = await self._tc.find_one({"id": thread_id})
        return _doc_to_thread(doc) if doc else None

    async def list_threads(self, workspace_id: str) -> list[ConversationThread]:
        cursor = self._tc.find({"workspace_id": workspace_id}).sort("updated_at", -1)
        return [_doc_to_thread(doc) for doc in await cursor.to_list(length=None)]

    async def update_thread(self, thread_id: str, updates: dict) -> ConversationThread | None:
        result = await self._tc.find_one_and_update(
            {"id": thread_id},
            {"$set": {**updates, "updated_at": datetime.now(UTC)}},
            return_document=True,
        )
        return _doc_to_thread(result) if result else None

    async def delete_thread(self, thread_id: str) -> bool:
        result = await self._tc.update_one(
            {"id": thread_id},
            {"$set": {"archived": True, "updated_at": datetime.now(UTC)}},
        )
        return result.matched_count > 0

    async def add_message(self, message: ConversationMessage) -> ConversationMessage:
        doc = _message_to_doc(message)
        await self._mc.insert_one(doc)
        return message

    async def list_messages(self, thread_id: str) -> list[ConversationMessage]:
        cursor = self._mc.find({"thread_id": thread_id}).sort("created_at", 1)
        return [_doc_to_message(doc) for doc in await cursor.to_list(length=None)]

    async def get_message(self, message_id: str) -> ConversationMessage | None:
        doc = await self._mc.find_one({"id": message_id})
        return _doc_to_message(doc) if doc else None

    async def delete_message(self, message_id: str) -> bool:
        result = await self._mc.delete_one({"id": message_id})
        return result.deleted_count > 0


def _thread_to_doc(thread: ConversationThread) -> dict:
    return {
        **thread.model_dump(mode="json"),
        "_id": thread.id,
    }


def _doc_to_thread(doc: dict) -> ConversationThread:
    doc.pop("_id", None)
    return ConversationThread(**doc)


def _message_to_doc(message: ConversationMessage) -> dict:
    return {
        **message.model_dump(mode="json"),
        "_id": message.id,
    }


def _doc_to_message(doc: dict) -> ConversationMessage:
    doc.pop("_id", None)
    return ConversationMessage(**doc)
