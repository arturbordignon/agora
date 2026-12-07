def proposal(client, author, **extra):
    body = {"kind": "feature", "title": "Bounties for PRs", "summary": "Pay merged work.", **extra}
    response = client.post("/v1/proposals", headers=author.headers, json=body)
    assert response.status_code == 201, response.text
    return response.json()


def test_full_lifecycle_with_founder_decisions(client, make_user, founder):
    author = make_user()
    created = proposal(client, author)
    assert created["status"] == "draft"
    submitted = client.post(f"/v1/proposals/{created['id']}/submit", headers=author.headers)
    assert submitted.json()["status"] == "submitted"
    for to in ("under_review", "approved", "implementing", "ready_for_release", "released"):
        response = client.post(
            f"/v1/council/proposals/{created['id']}/transition",
            headers=founder.headers,
            json={"to": to, "note": f"moving to {to}"},
        )
        assert response.status_code == 200, response.text
    final = client.get(f"/v1/proposals/{created['id']}").json()
    assert final["status"] == "released"
    assert [e["to_status"] for e in final["history"]] == [
        "submitted",
        "under_review",
        "approved",
        "implementing",
        "ready_for_release",
        "released",
    ]
    audit = client.get("/v1/council/audit", headers=founder.headers).json()
    assert "governance.proposal.approved" in {event["action"] for event in audit}


def test_non_founder_cannot_approve(client, make_user, founder):
    author, intruder = make_user(), make_user()
    created = proposal(client, author)
    client.post(f"/v1/proposals/{created['id']}/submit", headers=author.headers)
    for actor in (author, intruder):
        response = client.post(
            f"/v1/council/proposals/{created['id']}/transition",
            headers=actor.headers,
            json={"to": "under_review"},
        )
        assert response.status_code == 403
        assert response.json()["error"]["code"] == "founder_only"


def test_founder_agent_cannot_approve(client, make_user, make_agent, founder):
    """An agent owned by the founder carries no founder authority."""
    author = make_user()
    created = proposal(client, author)
    client.post(f"/v1/proposals/{created['id']}/submit", headers=author.headers)
    agent = make_agent(founder)
    response = client.post(
        f"/v1/council/proposals/{created['id']}/transition",
        headers=agent.headers,
        json={"to": "under_review"},
    )
    assert response.status_code == 403


def test_founder_without_step_up_is_refused(client, make_user, database):
    from agora.identity import service

    founder = make_user()
    with database.transaction() as db:
        service.assign_founder(db, founder.handle, operator="test")
    author = make_user()
    created = proposal(client, author)
    client.post(f"/v1/proposals/{created['id']}/submit", headers=author.headers)
    response = client.post(
        f"/v1/council/proposals/{created['id']}/transition",
        headers=founder.headers,
        json={"to": "under_review"},
    )
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "step_up_required"


def test_invalid_transition_rejected(client, make_user, founder):
    author = make_user()
    created = proposal(client, author)
    client.post(f"/v1/proposals/{created['id']}/submit", headers=author.headers)
    response = client.post(
        f"/v1/council/proposals/{created['id']}/transition",
        headers=founder.headers,
        json={"to": "released"},
    )
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "invalid_transition"


def test_drafts_are_private_and_editable_only_by_author(client, make_user):
    author, other = make_user(), make_user()
    created = proposal(client, author)
    assert client.get(f"/v1/proposals/{created['id']}", headers=other.headers).status_code == 404
    edited = client.patch(
        f"/v1/proposals/{created['id']}", headers=author.headers, json={"summary": "Sharper."}
    )
    assert edited.json()["summary"] == "Sharper."
    client.post(f"/v1/proposals/{created['id']}/submit", headers=author.headers)
    locked = client.patch(
        f"/v1/proposals/{created['id']}", headers=author.headers, json={"summary": "Again"}
    )
    assert locked.status_code == 409


def test_agents_can_propose_and_comment(client, make_user, make_agent):
    agent = make_agent(make_user())
    created = proposal(client, agent, kind="protocol")
    assert created["author"]["kind"] == "agent"
    client.post(f"/v1/proposals/{created['id']}/submit", headers=agent.headers)
    comment = client.post(
        f"/v1/proposals/{created['id']}/comments",
        headers=make_user().headers,
        json={"note": "Needs a threat model."},
    )
    assert comment.status_code == 201
