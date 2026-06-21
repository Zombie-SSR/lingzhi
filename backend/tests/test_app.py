import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.store import store


client = TestClient(app)


@pytest.fixture(autouse=True)
def reset_memory_store():
    store.users.clear()
    store.sessions.clear()
    store.waiting.clear()
    store.sockets.clear()
    yield
    store.users.clear()
    store.sessions.clear()
    store.waiting.clear()
    store.sockets.clear()


def test_provider_discovery_does_not_expose_keys() -> None:
    response = client.get("/api/providers")
    assert response.status_code == 200
    body = response.json()
    assert {item["id"] for item in body["providers"]} == {"openai", "anthropic"}
    assert "api_key" not in response.text.lower()


def test_emotion_and_two_user_match() -> None:
    first = "test-user-one"
    second = "test-user-two"
    initial_texts = {
        first: "最近压力很大，有点焦虑和不安",
        second: "工作让我很紧张，也很担心",
    }
    for client_id, text in initial_texts.items():
        response = client.post("/api/emotions/analyze", json={"client_id": client_id, "text": text})
        assert response.status_code == 200
        assert response.json()["emotion"]["label"]

    waiting = client.post("/api/matches", json={"client_id": first, "mode": "similar"})
    assert waiting.json()["status"] == "waiting"
    matched = client.post("/api/matches", json={"client_id": second, "mode": "similar"})
    body = matched.json()
    assert body["status"] == "matched"
    assert body["score"] > 0.7

    session = client.get(f"/api/sessions/{body['session_id']}?client_id={first}")
    assert session.status_code == 200
    assert session.json()["partner"]["client_id"] == second
    opening_messages = [message["content"] for message in session.json()["messages"] if not message["system"]]
    assert set(opening_messages[:2]) == set(initial_texts.values())


def test_leaving_closes_chat_notifies_partner_and_allows_rematch() -> None:
    first = "leaving-user-one"
    second = "leaving-user-two"
    for client_id, text in (
        (first, "最近压力很大，有点焦虑和不安"),
        (second, "工作让我很紧张，也很担心"),
    ):
        assert client.post(
            "/api/emotions/analyze",
            json={"client_id": client_id, "text": text},
        ).status_code == 200

    assert client.post("/api/matches", json={"client_id": first, "mode": "similar"}).json()["status"] == "waiting"
    matched = client.post("/api/matches", json={"client_id": second, "mode": "similar"}).json()
    session_id = matched["session_id"]

    with client.websocket_connect(f"/api/ws/{session_id}?client_id={second}") as websocket:
        left = client.post(f"/api/sessions/{session_id}/leave?client_id={first}")
        assert left.status_code == 200
        assert left.json()["all_departed"] is False
        event = websocket.receive_json()
        assert event["event"] == "session_closed"
        assert event["actor_id"] == first

    assert store.sessions[session_id].status == "closed"
    assert store.users[first].session_id is None
    assert store.users[second].session_id == session_id
    blocked = client.post(
        f"/api/sessions/{session_id}/messages",
        json={"client_id": second, "content": "还能发送吗"},
    )
    assert blocked.status_code == 409

    second_left = client.post(f"/api/sessions/{session_id}/leave?client_id={second}")
    assert second_left.status_code == 200
    assert second_left.json()["all_departed"] is True
    assert store.users[second].session_id is None

    assert client.post(
        "/api/emotions/analyze",
        json={"client_id": second, "text": "现在想重新找人聊聊"},
    ).status_code == 200
    rematch = client.post("/api/matches", json={"client_id": second, "mode": "similar"})
    assert rematch.json()["status"] == "waiting"


def test_demo_fallback() -> None:
    client_id = "test-user-without-partner"
    analyzed = client.post(
        "/api/emotions/analyze",
        json={"client_id": client_id, "text": "今天有点孤单，想找个人说说话"},
    )
    assert analyzed.status_code == 200
    queued = client.post("/api/matches", json={"client_id": client_id, "mode": "similar"})
    assert queued.json()["status"] == "waiting"

    # Move the isolated test user past the configured timeout without sleeping.
    store.users[client_id].queued_at = store.users[client_id].queued_at.replace(year=2020)
    matched = client.post("/api/matches", json={"client_id": client_id, "mode": "similar"})
    assert matched.json()["status"] == "matched"
    assert matched.json()["partner"]["kind"] == "demo"


def test_dissimilar_emotions_are_not_forced_to_match() -> None:
    users = (
        ("happy-test-user", "今天特别开心兴奋，一切都太棒了"),
        ("angry-test-user", "我非常愤怒难过，真的气死了"),
    )
    for client_id, text in users:
        analyzed = client.post(
            "/api/emotions/analyze",
            json={"client_id": client_id, "text": text},
        )
        assert analyzed.status_code == 200

    first = client.post("/api/matches", json={"client_id": users[0][0], "mode": "similar"})
    second = client.post("/api/matches", json={"client_id": users[1][0], "mode": "similar"})
    assert first.json()["status"] == "waiting"
    assert second.json()["status"] == "waiting"
    assert not store.sessions
