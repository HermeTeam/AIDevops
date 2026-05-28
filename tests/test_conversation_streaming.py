

def test_thread_crud_and_plan_persistence(client):
    create_thread = client.post("/api/threads", json={"title": "Initial planning thread"})
    assert create_thread.status_code == 200
    thread_id = create_thread.json()["thread"]["id"]

    plan_response = client.post(
        "/api/control-plane/plan",
        json={
            "prompt": "Plan a SaaS web app on AWS under $300/month",
            "session_id": "thread-plan-session",
            "thread_id": thread_id,
        },
    )
    assert plan_response.status_code == 200

    detail = client.get(f"/api/threads/{thread_id}")
    assert detail.status_code == 200
    payload = detail.json()
    assert payload["thread"]["capsule_ids"]
    assert payload["thread"]["artifact_ids"]
    assert len(payload["messages"]) == 2
    assert payload["messages"][0]["role"] == "user"
    assert payload["messages"][1]["role"] == "assistant"

    rename = client.patch(f"/api/threads/{thread_id}", json={"title": "Renamed thread"})
    assert rename.status_code == 200
    assert rename.json()["thread"]["title"] == "Renamed thread"

    archive = client.delete(f"/api/threads/{thread_id}")
    assert archive.status_code == 200
    assert archive.json()["status"] == "archived"


def test_streaming_chat_emits_required_events_and_persists_thread(client):
    response = client.post(
        "/api/chat/stream",
        json={
            "prompt": "Plan a public media upload service on AWS under $250/month",
            "session_id": "stream-session",
        },
    )
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")

    body = response.text
    assert '"type": "text_delta"' in body
    assert '"type": "capsule_ref"' in body
    assert '"type": "artifact_ref"' in body
    assert '"type": "tool_call_start"' in body
    assert '"type": "tool_result"' in body
    assert '"type": "done"' in body

    threads = client.get("/api/threads")
    assert threads.status_code == 200
    thread_list = threads.json()["threads"]
    assert len(thread_list) >= 1
    latest_thread_id = thread_list[0]["id"]

    detail = client.get(f"/api/threads/{latest_thread_id}")
    assert detail.status_code == 200
    payload = detail.json()
    assert len(payload["messages"]) >= 2
    roles = {message["role"] for message in payload["messages"]}
    assert "user" in roles
    assert "assistant" in roles


def test_in_memory_repo_implements_async_interface():
    """Verify InMemoryConversationRepo satisfies the ConversationRepo protocol."""
    from smart_mcp_control_plane.services.conversation_repo import ConversationRepo, InMemoryConversationRepo

    repo = InMemoryConversationRepo()
    assert isinstance(repo, ConversationRepo)
    # Protocol check: async methods should exist
    assert hasattr(repo, "connect")
    assert hasattr(repo, "close")
    assert hasattr(repo, "create_thread")
    assert hasattr(repo, "get_thread")
    assert hasattr(repo, "list_threads")
    assert hasattr(repo, "update_thread")
    assert hasattr(repo, "delete_thread")
    assert hasattr(repo, "add_message")
    assert hasattr(repo, "list_messages")
    assert hasattr(repo, "get_message")
    assert hasattr(repo, "delete_message")


def test_mongo_repo_type_consistency():
    """Verify MongoConversationRepo structure matches ConversationRepo protocol."""
    from smart_mcp_control_plane.services.conversation_repo import ConversationRepo
    from smart_mcp_control_plane.services.mongo_conversation_repo import MongoConversationRepo

    repo = MongoConversationRepo(uri="mongodb://localhost:27017", database_name="test-db")
    assert isinstance(repo, ConversationRepo)
    assert hasattr(repo, "connect")
    assert hasattr(repo, "close")
    assert hasattr(repo, "create_thread")
    assert hasattr(repo, "get_thread")
    assert hasattr(repo, "list_threads")
    assert hasattr(repo, "update_thread")
    assert hasattr(repo, "delete_thread")
    assert hasattr(repo, "add_message")
    assert hasattr(repo, "list_messages")
    assert hasattr(repo, "get_message")
    assert hasattr(repo, "delete_message")


def test_mongo_repo_thread_document_roundtrip():
    """Verify MongoConversationRepo can serialize/deserialize a thread."""
    from smart_mcp_control_plane.services.mongo_conversation_repo import _thread_to_doc, _doc_to_thread
    from smart_mcp_control_plane.domain.conversation import ConversationThread

    thread = ConversationThread(
        workspace_id="ws-1",
        organization_id="org-1",
        user_id="u-1",
        agent_id="a-1",
        title="test thread",
        capsule_ids=["cap-1"],
    )
    doc = _thread_to_doc(thread)
    assert doc["_id"] == thread.id
    assert doc["workspace_id"] == "ws-1"
    restored = _doc_to_thread(doc)
    assert restored.id == thread.id
    assert restored.title == "test thread"


def test_mongo_repo_message_document_roundtrip():
    """Verify MongoConversationRepo can serialize/deserialize a message."""
    from smart_mcp_control_plane.services.mongo_conversation_repo import _message_to_doc, _doc_to_message
    from smart_mcp_control_plane.domain.conversation import ConversationMessage, MessageRole, ContentPartType, MessageContentPart

    message = ConversationMessage(
        thread_id="thread-1",
        role=MessageRole.user,
        content_parts=[MessageContentPart(type=ContentPartType.text, text="hello world")],
    )
    doc = _message_to_doc(message)
    assert doc["_id"] == message.id
    assert doc["thread_id"] == "thread-1"
    restored = _doc_to_message(doc)
    assert restored.id == message.id
    assert restored.content_parts[0].text == "hello world"
