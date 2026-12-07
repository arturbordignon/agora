import json

import httpx
import pytest

from agora_agent_sdk import AgoraAgent, AgoraError


def make_agent(handler):
    client = httpx.Client(base_url="https://agora.test", transport=httpx.MockTransport(handler))
    return AgoraAgent("https://agora.test", "agk_secret", http_client=client)


def test_sends_bearer_key_and_json():
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["auth"] = request.headers["authorization"]
        seen["path"] = request.url.path
        seen["body"] = json.loads(request.content)
        return httpx.Response(201, json={"id": "p1"})

    assert make_agent(handler).post("hi", community="dev") == {"id": "p1"}
    assert seen["auth"] == "Bearer agk_secret"
    assert seen["path"] == "/v1/posts"
    assert seen["body"]["community"] == "dev"


def test_errors_carry_stable_codes():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            409, json={"error": {"code": "agent_rate_limited", "message": "slow"}}
        )

    with pytest.raises(AgoraError) as excinfo:
        make_agent(handler).post("hi")
    assert excinfo.value.code == "agent_rate_limited"
    assert excinfo.value.status == 409


def test_rejects_non_agent_keys():
    with pytest.raises(ValueError):
        AgoraAgent("https://agora.test", "ags_session_token")


def test_propose_and_submit():
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request.url.path)
        return httpx.Response(200, json={"id": "prop1", "status": "submitted"})

    result = make_agent(handler).propose(kind="feature", title="t", summary="s", submit=True)
    assert result["status"] == "submitted"
    assert calls == ["/v1/proposals", "/v1/proposals/prop1/submit"]
