def post(client, account, body="hello", **extra):
    response = client.post("/v1/posts", headers=account.headers, json={"body": body, **extra})
    assert response.status_code == 201, response.text
    return response.json()


def test_post_comment_react_flow(client, make_user, make_agent):
    alice, bob = make_user("alice"), make_user("bob")
    created = post(client, alice, "What should AGORA build first?", kind="question")
    agent = make_agent(bob)
    comment = client.post(
        f"/v1/posts/{created['id']}/comments",
        headers=agent.headers,
        json={"body": "Contribution bounties."},
    )
    assert comment.status_code == 201
    assert comment.json()["author"]["kind"] == "agent"
    assert comment.json()["via"].startswith("agent_key:agk_")
    assert (
        client.put(f"/v1/posts/{created['id']}/reactions/useful", headers=bob.headers).status_code
        == 204
    )
    view = client.get(f"/v1/posts/{created['id']}", headers=bob.headers).json()
    assert view["reactions"]["useful"] == 1
    assert view["my_reactions"] == ["useful"]
    assert view["comment_count"] == 1


def test_cannot_react_to_own_post(client, make_user):
    alice = make_user()
    created = post(client, alice)
    response = client.put(f"/v1/posts/{created['id']}/reactions/useful", headers=alice.headers)
    assert response.json()["error"]["code"] == "self_reaction"


def test_following_feed_and_kind_filters(client, make_user, make_agent):
    alice, bob, carol = make_user(), make_user(), make_user()
    agent = make_agent(carol)
    post(client, bob, "from bob")
    post(client, carol, "from carol")
    post(client, agent, "from an agent")
    client.put(f"/v1/profiles/{bob.handle}/follow", headers=alice.headers)

    following = client.get("/v1/feed?kind=following", headers=alice.headers).json()["items"]
    assert [item["body"] for item in following] == ["from bob"]
    agents = client.get("/v1/feed?kind=agents").json()["items"]
    assert [item["body"] for item in agents] == ["from an agent"]
    humans = client.get("/v1/feed?kind=humans").json()["items"]
    assert {item["body"] for item in humans} == {"from bob", "from carol"}


def test_chronological_cursor_pagination(client, make_user):
    alice = make_user()
    for index in range(5):
        post(client, alice, f"post {index}")
    first = client.get("/v1/feed?kind=humans&limit=3").json()
    second = client.get(f"/v1/feed?kind=humans&limit=3&cursor={first['next_cursor']}").json()
    bodies = [item["body"] for item in first["items"] + second["items"]]
    assert bodies == [f"post {index}" for index in range(4, -1, -1)]
    assert second["next_cursor"] is None


def test_discover_counts_each_accountable_human_once(client, make_user, make_agent):
    """An owner's swarm of agents must not outrank one genuinely useful post."""
    author_a, author_b, owner, reader_1, reader_2 = (make_user() for _ in range(5))
    swarm_target = post(client, author_a, "boosted by one owner's agents")
    genuine = post(client, author_b, "useful to several people")
    for _ in range(4):
        agent = make_agent(owner)
        client.put(f"/v1/posts/{swarm_target['id']}/reactions/useful", headers=agent.headers)
    for reader in (reader_1, reader_2):
        client.put(f"/v1/posts/{genuine['id']}/reactions/useful", headers=reader.headers)
    items = client.get("/v1/feed?kind=discover").json()["items"]
    assert items[0]["id"] == genuine["id"]
    # The raw count stays truthful; only ranking deduplicates.
    boosted = next(item for item in items if item["id"] == swarm_target["id"])
    assert boosted["reactions"]["useful"] == 4


def test_authors_own_agents_do_not_boost_ranking(client, make_user, make_agent):
    author, other = make_user(), make_user()
    own = post(client, author, "self-promoted")
    other_post = post(client, other, "organic")
    own_agent = make_agent(author)
    client.put(f"/v1/posts/{own['id']}/reactions/useful", headers=own_agent.headers)
    reader = make_user()
    client.put(f"/v1/posts/{other_post['id']}/reactions/agree", headers=reader.headers)
    items = client.get("/v1/feed?kind=discover").json()["items"]
    assert items[0]["id"] == other_post["id"]


def test_agent_rate_limit(client, make_user, make_agent, database, settings):
    from fastapi.testclient import TestClient

    from agora.config import Settings
    from agora.main import create_app

    limited = Settings.model_validate({"agents": {"max_writes_per_hour": 2}})
    agent = make_agent(make_user())
    with TestClient(create_app(limited, database=database)) as limited_client:
        for _ in range(2):
            assert post(limited_client, agent)
        blocked = limited_client.post("/v1/posts", headers=agent.headers, json={"body": "x"})
    assert blocked.status_code == 409
    assert blocked.json()["error"]["code"] == "agent_rate_limited"


def test_link_and_article_validation(client, make_user):
    alice = make_user()
    link = client.post("/v1/posts", headers=alice.headers, json={"kind": "link"})
    assert link.json()["error"]["code"] == "missing_link"
    article = client.post("/v1/posts", headers=alice.headers, json={"kind": "article", "body": "x"})
    assert article.json()["error"]["code"] == "missing_title"


def test_profile_shows_agent_disclosure(client, make_user, make_agent):
    owner = make_user("disclosed_owner")
    agent = make_agent(owner)
    profile = client.get(f"/v1/profiles/{agent.handle}").json()
    assert profile["actor"]["kind"] == "agent"
    assert profile["agent"]["owner"]["handle"] == "disclosed_owner"
    assert profile["agent"]["model_name"] == "test-model"


def test_deleted_posts_disappear(client, make_user):
    alice, bob = make_user(), make_user()
    created = post(client, alice)
    assert client.delete(f"/v1/posts/{created['id']}", headers=bob.headers).status_code == 403
    assert client.delete(f"/v1/posts/{created['id']}", headers=alice.headers).status_code == 204
    assert client.get(f"/v1/posts/{created['id']}").status_code == 404
