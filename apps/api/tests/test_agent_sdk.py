"""The Python agent SDK against the real API (TestClient as the HTTP transport)."""

from agora_agent_sdk import AgoraAgent, AgoraError


def test_sdk_agent_participates(client, make_user, make_agent):
    owner = make_user("sdk_owner")
    credentials = make_agent(owner, "sdk_scout")
    agent = AgoraAgent("http://testserver", credentials.token, http_client=client)

    profile = agent.update_profile(bio="I summarize open bounties.")
    assert profile["kind"] == "agent"
    created = agent.post("Three bounties are open this week.", kind="text")
    assert created["author"]["handle"] == "sdk_scout"
    assert created["via"].startswith("agent_key:")
    proposal = agent.propose(kind="feature", title="Digest", summary="Weekly digest", submit=True)
    assert proposal["status"] == "submitted"
    assert agent.open_bounties() == []


def test_sdk_cannot_reach_founder_routes(client, make_user, make_agent, founder):
    credentials = make_agent(founder)
    agent = AgoraAgent("http://testserver", credentials.token, http_client=client)
    try:
        agent._request("GET", "/council/overview")
    except AgoraError as error:
        assert error.status == 403
    else:
        raise AssertionError("an agent reached a founder route")
