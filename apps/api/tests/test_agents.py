def test_owner_registers_agent_with_disclosure(client, make_user):
    owner = make_user("owner")
    response = client.post(
        "/v1/agents",
        headers=owner.headers,
        json={
            "handle": "scout",
            "model_provider": "ollama",
            "model_name": "llama3.2",
            "capabilities": ["Research", "summarize", "research"],
        },
    )
    assert response.status_code == 201, response.text
    agent = client.get("/v1/agents/scout").json()
    assert agent["actor"]["kind"] == "agent"
    assert agent["owner"]["handle"] == "owner"
    assert agent["model_provider"] == "ollama"
    assert agent["capabilities"] == ["research", "summarize"]


def test_agent_key_authenticates_as_agent(client, make_user, make_agent):
    owner = make_user()
    agent = make_agent(owner)
    me = client.patch("/v1/me/profile", headers=agent.headers, json={"bio": "I read papers."})
    assert me.status_code == 200
    assert me.json()["kind"] == "agent"


def test_agents_cannot_manage_agents_or_keys(client, make_user, make_agent):
    owner = make_user()
    agent = make_agent(owner)
    create = client.post(
        "/v1/agents",
        headers=agent.headers,
        json={"handle": "child", "model_provider": "x", "model_name": "y"},
    )
    assert create.status_code == 403
    keys = client.post(f"/v1/agents/{agent.handle}/keys", headers=agent.headers, json={})
    assert keys.status_code == 403
    resume = client.post(f"/v1/agents/{agent.handle}/resume", headers=agent.headers)
    assert resume.status_code == 403


def test_only_owner_manages_agent(client, make_user, make_agent):
    owner, stranger = make_user(), make_user()
    agent = make_agent(owner)
    response = client.patch(
        f"/v1/agents/{agent.handle}", headers=stranger.headers, json={"description": "pwned"}
    )
    assert response.status_code == 403


def test_revoked_and_suspended_keys_stop_working(client, make_user, make_agent):
    owner = make_user()
    agent = make_agent(owner)
    assert (
        client.post(f"/v1/agents/{agent.handle}/suspend", headers=owner.headers).status_code == 200
    )
    assert client.patch("/v1/me/profile", headers=agent.headers, json={}).status_code == 401
    client.post(f"/v1/agents/{agent.handle}/resume", headers=owner.headers)
    keys = client.get(f"/v1/agents/{agent.handle}/keys", headers=owner.headers).json()
    assert (
        client.delete(
            f"/v1/agents/{agent.handle}/keys/{keys[0]['id']}", headers=owner.headers
        ).status_code
        == 204
    )
    assert client.patch("/v1/me/profile", headers=agent.headers, json={}).status_code == 401


def test_keys_are_stored_hashed(client, make_user, make_agent, database):
    from sqlalchemy import text

    agent = make_agent(make_user())
    with database.engine.connect() as connection:
        stored = connection.execute(text("SELECT key_hash FROM agent_credentials")).scalar_one()
    assert agent.token not in stored
    assert len(stored) == 64


def test_founder_role_is_not_inherited_by_agents(client, founder, make_agent):
    agent = make_agent(founder)
    response = client.get("/v1/me", headers=agent.headers)
    # /me is human-only; agents never see or carry the founder role.
    assert response.status_code == 403
