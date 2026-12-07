"""Chat pictures must reach the chosen vision model, including after edits and retries."""
import base64
from io import BytesIO

import pytest
from PIL import Image

from agent_system.core.auth.manager import auth_manager
from agent_system.core.auth.models import UserRole
from agent_system.core.director import Director
from agent_system.core.vision import MAX_BYTES, VISION_FAILURE, validate_images


def picture(color, fmt="PNG"):
    buf = BytesIO()
    Image.new("RGB", (7, 4), color).save(buf, format=fmt)
    return f"data:image/{fmt.lower()};base64," + base64.b64encode(buf.getvalue()).decode()


def member(client, name):
    auth_manager.create_user(name, "visual-test-password", UserRole.USER, auth_manager.get_user_by_username("admin").id)
    token = client.post("/api/auth/login", json={"username": name, "password": "visual-test-password"}).json()["access_token"]
    return {"Authorization": "Bearer " + token}


class Capture:
    provider = "groq"
    model_name = "test-vision"

    def __init__(self, fail=False):
        self.calls = []
        self.last_result = {}
        self.fail = fail

    def complete(self, system_prompt, user_message, temperature, max_tokens):
        self.calls.append(user_message)
        self.last_result = {"status_code": 503 if self.fail else 200}
        return "Error: provider busy" if self.fail else "7"


def test_image_turn_is_private_repeatable_and_cleaned_up(client, database, monkeypatch):
    capture = Capture()
    monkeypatch.setattr(Director, "_connector_for", lambda self, cfg: capture)
    user = member(client, "picture-owner")
    other = member(client, "other-user")
    images = [picture("red"), picture("blue", "JPEG")]

    def post(body, headers=user):
        return client.post("/api/task", headers=headers, json=body)

    first = post({"task": "Count the shapes", "images": images}).json()
    cid = first["conversation_id"]
    endpoint = "/api/conversations/" + cid
    convo = client.get(endpoint, headers=user).json()
    ids = convo["messages"][0]["image_ids"]
    sources = [endpoint + "/images/" + digest for digest in ids]
    assert len(ids) == 2 and len(capture.calls) == 1
    assert [p["image_url"]["url"] for p in capture.calls[0][1:]] == images
    assert "Count the shapes" in capture.calls[0][0]["text"]
    assert convo["messages"][-1]["content"] == "7" and "base64" not in str(convo)
    for url, src in zip(sources, images):
        response = client.get(url, headers=user)
        assert response.content == base64.b64decode(src.split(",")[1])
        assert response.headers["content-type"] == src[5:src.index(";")]
        assert client.get(url, headers=other).status_code == 404
        assert client.get(url).status_code in (401, 403)
    assert post({"task":"Continue", "conversation_id":cid, "image_source":convo["messages"][0]["id"]}, other).status_code == 403
    assert post({"task":"Continue", "image_source":convo["messages"][0]["id"]}).status_code == 400
    turns = [first["session_id"]]
    for action, index in (("send", 0), ("edit", 0), ("retry", -1)):
        current = client.get(endpoint, headers=user).json()
        params = {"task": "A follow-up", "conversation_id": cid, "action": action,
                  "expected_revision": current["revision"], "branch_id": current["branch_id"]}
        field = "image_source" if action == "send" else "message_id"
        params[field] = current["messages"][index]["id"]
        result = post(params)
        assert result.status_code == 200
        turns.append(result.json()["session_id"])
        assert [p["image_url"]["url"] for p in capture.calls[-1][1:]] == images
    assert len(capture.calls) == 4
    for sid in turns:
        assert database.delete_session(sid)
        expected = 404 if sid == turns[-1] else 200
        assert client.get(sources[0], headers=user).status_code == expected
    from agent_system.core.vision import image_key
    assert all(database.get_document(image_key(cid, digest)) is None for digest in ids)


def test_failed_vision_is_not_an_answer_or_a_text_fallback(client, monkeypatch):
    capture = Capture(fail=True)
    monkeypatch.setattr(Director, "_connector_for", lambda self, cfg: capture)
    user = member(client, "unavailable-vision")
    first = client.post("/api/task", headers=user, json={"task": "Count", "images": [picture("blue")]}).json()
    session = client.get("/api/task/" + first["session_id"] + "/status", headers=user).json()
    convo = client.get("/api/conversations/" + first["conversation_id"], headers=user).json()
    assert len(capture.calls) == 1 and session["status"] == "failed"
    assert convo["messages"][-1]["content"] == session["final_synthesis"] == VISION_FAILURE
    assert "base64" not in str(session)


def test_validation_and_body_limits(client, headers):
    valid = picture("purple")
    invalid = ["https://example.com/x.jpg", "data:image/png;base64,bad", valid.replace("image/png", "image/jpeg"),
               "data:image/png;base64," + base64.b64encode(b"not an image").decode()]
    for value in invalid:
        with pytest.raises(ValueError):
            validate_images([value])
    for pics in ([valid] * 4, ["data:image/png;base64," + ("A" * ((MAX_BYTES * 4 // 3) + 4))]):
        with pytest.raises(ValueError):
            validate_images(pics)
    assert client.post("/api/task", headers=headers, json={"task":"X","images":[valid] * 4}).status_code == 400
    malformed = client.post("/api/task", headers=headers, json={"task": "", "images": [valid, {}]})
    assert malformed.status_code == 422 and valid not in malformed.text
    assert client.post("/api/task", headers=headers, content=b" " * (5 * 1024 * 1024 + 1)).status_code == 413


@pytest.mark.parametrize("provider", ["groq", "openrouter", "nvidia"])
def test_provider_receives_selected_visual_model_and_native_content(client, headers, monkeypatch, provider):
    from agent_system.core.connectors.groq_connector import GroqConnector
    from agent_system.core.connectors.openrouter_connector import OpenRouterConnector
    from agent_system.core.settings_manager import settings_manager
    config = settings_manager.get_settings()
    config["director"]["provider"] = provider
    monkeypatch.setattr(Director, "get_settings", lambda self: config)
    vision_provider = "groq" if provider == "nvidia" else provider
    monkeypatch.setenv(f"NAML_{vision_provider.upper()}_VISION_MODEL", "selected-vision")
    sent = []
    def capture(self, system_prompt, user_message, temperature, max_tokens):
        sent.append((self.model_name, user_message))
        return "7"
    monkeypatch.setattr(GroqConnector if vision_provider == "groq" else OpenRouterConnector, "complete", capture)
    src = picture("orange", "WEBP")
    answer = client.post("/api/task", headers=headers, json={"task":"inspect this", "images":[src]}).json()
    status = client.get("/api/task/" + answer["session_id"] + "/status", headers=headers).json()
    assert status["status"] == "complete" and status["execution"]["route"] == "vision"
    assert len(sent) == 1 and sent[0][0] == "selected-vision"
    assert sent[0][1][-1] == {"type":"image_url", "image_url":{"url":src}}


def test_openrouter_http_payload_uses_original_images_and_excludes_answers(client, headers, monkeypatch):
    from agent_system.core.connectors import openrouter_connector
    from agent_system.core.settings_manager import settings_manager
    import requests

    config = settings_manager.get_settings()
    config["director"]["provider"] = "openrouter"
    monkeypatch.setattr(Director, "get_settings", lambda self: config)
    monkeypatch.setenv("OPENROUTER_API_KEY", "test")
    phases = []
    def capture(url, *, headers, json, timeout):
        phases.append(json)
        response = requests.Response()
        response.status_code = 200
        response._content = b'{"choices":[{"finish_reason":"stop", "message":{"content":"7"}}]}'
        return response
    monkeypatch.setattr(openrouter_connector.requests, "post", capture)
    pictures = [picture("navy"), picture("orange", "JPEG")]
    first = client.post("/api/task", headers=headers, json={"task": "What colors?", "images": pictures}).json()
    status = client.get("/api/task/" + first["session_id"] + "/status", headers=headers).json()
    assert status["status"] == "complete" and len(phases) == 1
    assert phases[0]["model"] == "google/gemini-3-flash-preview"
    user = phases[0]["messages"][-1]
    assert user["role"] == "user" and "What colors?" in user["content"][0]["text"]
    assert user["content"][1:] == [{"type":"image_url","image_url":{"url":p}} for p in pictures]


def test_body_limit_with_chunked_upload(client, headers):
    from agent_system.api.task_body import MAX_BODY
    chunks = iter([b" " * (MAX_BODY // 2), b" " * (MAX_BODY // 2), b" "])
    response = client.post("/api/task", content=chunks, headers={**headers, "Content-Type":"application/json"})
    assert response.status_code == 413
