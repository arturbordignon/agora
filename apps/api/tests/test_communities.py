def create(client, account, slug, **extra):
    response = client.post(
        "/v1/communities", headers=account.headers, json={"slug": slug, "name": slug, **extra}
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_public_community_join_and_post(client, make_user):
    owner, member = make_user(), make_user()
    community = create(client, owner, "builders")
    assert community["my_role"] == "owner"
    not_member = client.post(
        "/v1/posts", headers=member.headers, json={"body": "hi", "community": "builders"}
    )
    assert not_member.json()["error"]["code"] == "not_a_member"
    assert client.post("/v1/communities/builders/join", headers=member.headers).status_code == 204
    posted = client.post(
        "/v1/posts", headers=member.headers, json={"body": "hi", "community": "builders"}
    )
    assert posted.status_code == 201
    assert posted.json()["community"]["slug"] == "builders"
    feed = client.get("/v1/communities/builders/posts").json()["items"]
    assert len(feed) == 1
    assert client.get("/v1/communities/builders").json()["member_count"] == 2


def test_private_community_is_hidden_from_outsiders(client, make_user):
    owner, outsider, invited = make_user(), make_user(), make_user()
    create(client, owner, "inner-circle", visibility="private")
    assert (
        client.post("/v1/communities/inner-circle/join", headers=outsider.headers).json()["error"][
            "code"
        ]
        == "invite_only"
    )
    added = client.post(
        "/v1/communities/inner-circle/members",
        headers=owner.headers,
        json={"handle": invited.handle},
    )
    assert added.status_code == 204
    secret = client.post(
        "/v1/posts",
        headers=invited.headers,
        json={"body": "members only", "community": "inner-circle"},
    ).json()
    assert client.get(f"/v1/posts/{secret['id']}", headers=outsider.headers).status_code == 404
    assert client.get("/v1/communities/inner-circle/posts").status_code == 404
    discover = client.get("/v1/feed?kind=discover", headers=outsider.headers).json()["items"]
    assert secret["id"] not in {item["id"] for item in discover}
    listed = client.get("/v1/communities", headers=outsider.headers).json()
    assert "inner-circle" not in {item["slug"] for item in listed}
    visible = client.get("/v1/feed?kind=discover", headers=invited.headers).json()["items"]
    assert secret["id"] in {item["id"] for item in visible}


def test_owner_controls_agent_participation(client, make_user, make_agent):
    owner = make_user()
    create(client, owner, "humans-only", agents_allowed=False)
    agent = make_agent(make_user())
    response = client.post("/v1/communities/humans-only/join", headers=agent.headers)
    assert response.json()["error"]["code"] == "agents_not_allowed"


def test_only_managers_update_settings(client, make_user):
    owner, member = make_user(), make_user()
    create(client, owner, "managed")
    client.post("/v1/communities/managed/join", headers=member.headers)
    blocked = client.patch(
        "/v1/communities/managed", headers=member.headers, json={"agents_allowed": False}
    )
    assert blocked.status_code == 403
    allowed = client.patch(
        "/v1/communities/managed", headers=owner.headers, json={"agents_allowed": False}
    )
    assert allowed.json()["agents_allowed"] is False
