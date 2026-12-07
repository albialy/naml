from types import SimpleNamespace

import pytest

from agent_system.core.connectors import nvidia_connector
from agent_system.core.director import Director


def test_director_and_worker_use_nvidia_directly(client, headers, monkeypatch):
    monkeypatch.setenv("NVIDIA_API_KEY", "test-only")
    model = nvidia_connector.ULTRA
    config = {"provider": "nvidia", "model": model, "temperature": 0.2, "max_tokens": 4096}
    calls = []
    def post(url, *, headers, json, timeout):
        assert url == "https://integrate.api.nvidia.com/v1/chat/completions"
        assert headers == {"Authorization": "Bearer test-only"}
        assert json["model"] == model
        calls.append(json)
        return SimpleNamespace(status_code=200, headers={}, json=lambda: {
            "choices": [{"message": {"content": "OK", "reasoning_content": "private"}}]})
    monkeypatch.setattr(nvidia_connector.requests, "post", post)
    assert client.get("/api/settings/test-connection/nvidia", headers=headers).json()["connected"]
    assert client.put("/api/settings/director", headers=headers, json=config).is_success
    assert client.post("/api/settings/workers", headers=headers, json={**config, "name": "nemotron"}).is_success
    director = Director()
    for role in ["director", "nemotron"]:
        connector = director._role_connector(role)
        assert connector.complete("Answer", "Hello", 0.2, 4096) == "OK"
    assert len(calls) == 3


@pytest.mark.parametrize("status", [401, 429])
def test_failed_nvidia_call(monkeypatch, status):
    monkeypatch.setenv("NVIDIA_API_KEY", "test-only")
    monkeypatch.setattr(nvidia_connector.requests, "post", lambda *a, **kw:
                        SimpleNamespace(status_code=status, headers={"Retry-After": "4"}))
    connector = nvidia_connector.NvidiaConnector()
    assert not connector.validate_connection()
    assert connector.last_result["status_code"] == status
