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
