"""End to end: a pull request becomes money in a contributor's payout.

All payments here go through the sandbox provider and its signed webhooks.
"""

import json
import uuid

from agora.ledger import reconcile
from agora.payments.providers.base import EventType

PR = "https://github.com/agora-dev/agora/pull/42"


def create_bounty(client, founder, amount=50_000, **extra):
    body = {
        "title": "Add Pix checkout adapter",
        "description": "Implement the adapter.",
        "acceptance_criteria": "Tests pass against the provider sandbox.",
        "amount_minor": amount,
        "currency": "BRL",
        **extra,
    }
    response = client.post("/v1/council/bounties", headers=founder.headers, json=body)
    assert response.status_code == 201, response.text
    return response.json()


def fund(client, founder, bounty_id, key=None):
    response = client.post(
        f"/v1/council/bounties/{bounty_id}/fund",
        headers={**founder.headers, "Idempotency-Key": key or uuid.uuid4().hex},
    )
    assert response.status_code == 200, response.text
    return response.json()


def provider_id(checkout_url):
    return checkout_url.rsplit("/", 1)[1]


def complete_checkout(client, founder, bounty, outcome="succeeded"):
    pid = provider_id(bounty["funding"]["checkout_url"])
    response = client.post(
        f"/v1/sandbox/checkouts/{pid}/complete",
        headers=founder.headers,
        json={"outcome": outcome},
    )
    assert response.status_code == 204, response.text


def open_bounty(client, founder, amount=50_000):
    bounty = fund(client, founder, create_bounty(client, founder, amount)["id"])
    complete_checkout(client, founder, bounty)
    return client.get(f"/v1/bounties/{bounty['id']}", headers=founder.headers).json()


def verify(client, claim, account):
    response = client.post(f"/v1/bounty-claims/{claim['id']}/verify", headers=account.headers)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["verified_at"] is not None, body["verification_error"]
    return body


def assert_reconciled(database):
    with database.transaction() as db:
        report = reconcile.run(db)
    assert report.ok, [check for check in report.checks if not check.ok]


def test_pr_to_payout(client, founder, make_user, database):
    contributor = make_user("contributor")
    bounty = open_bounty(client, founder)
    assert bounty["status"] == "open"
    assert bounty["funding"]["livemode"] is False

    claim = client.post(
        f"/v1/bounties/{bounty['id']}/claims",
        headers=contributor.headers,
        json={"pr_url": PR, "note": "Implemented with tests."},
    )
    assert claim.status_code == 201, claim.text
    assert claim.json()["claim_code"].startswith("agora-claim-")
    verified = verify(client, claim.json(), contributor)
    assert verified["pr_author_login"] == "octocat"
    assert verified["merge_commit_sha"] == "abc123"
    awarded = client.post(
        f"/v1/council/bounty-claims/{claim.json()['id']}/award",
        headers=founder.headers,
        json={"note": "Merged."},
    )
    assert awarded.json()["status"] == "accepted"

    earnings = client.get("/v1/me/earnings", headers=contributor.headers).json()
    brl = earnings["currencies"][0]
    assert brl["awarded_minor"] == 50_000
    # Not withdrawable until the payout account is verified at the provider.
    assert brl["available_minor"] == 0
    blocked = client.post(
        "/v1/me/payouts",
        headers=contributor.headers,
        json={"currency": "BRL"},
    )
    assert blocked.json()["error"]["code"] == "recipient_not_active"

    client.post("/v1/me/payout-account", headers=contributor.headers)
    client.post(
        "/v1/sandbox/payout-account/complete",
        headers=contributor.headers,
        json={"outcome": "succeeded"},
    )
    assert (
        client.get("/v1/me/earnings", headers=contributor.headers).json()["currencies"][0][
            "available_minor"
        ]
        == 50_000
    )

    payout = client.post(
        "/v1/me/payouts",
        headers=contributor.headers,
        json={"currency": "BRL"},
    ).json()
    # One payout per earning (here, one bounty award).
    assert len(payout) == 1
    payout = payout[0]
    assert payout["status"] == "processing"
    during = client.get("/v1/me/earnings", headers=contributor.headers).json()["currencies"][0]
    assert during["available_minor"] == 0
    assert during["processing_minor"] == 50_000
    client.post(
        f"/v1/sandbox/payouts/{payout['id']}/complete",
        headers=contributor.headers,
        json={"outcome": "succeeded"},
    )
    after = client.get("/v1/me/earnings", headers=contributor.headers).json()["currencies"][0]
    assert after == {
        "currency": "BRL",
        "awarded_minor": 50_000,
        "paid_out_minor": 50_000,
        "processing_minor": 0,
        "available_minor": 0,
        "owed_minor": 0,
    }
    assert_reconciled(database)


def test_platform_fee_goes_to_revenue(client, make_user, database, founder, github):
    from fastapi.testclient import TestClient

    from agora.config import Settings
    from agora.ledger import service as ledger
    from agora.main import create_app

    settings = Settings.model_validate({"bounties": {"platform_fee_bps": 1000}})
    with TestClient(create_app(settings, database=database, pull_requests=github)) as fee_client:
        bounty = open_bounty(fee_client, founder, amount=10_001)
        assert bounty["fee_minor"] == 1000
        contributor = make_user()
        claim = fee_client.post(
            f"/v1/bounties/{bounty['id']}/claims", headers=contributor.headers, json={"pr_url": PR}
        ).json()
        verify(fee_client, claim, contributor)
        fee_client.post(
            f"/v1/council/bounty-claims/{claim['id']}/award", headers=founder.headers, json={}
        )
        earned = fee_client.get("/v1/me/earnings", headers=contributor.headers).json()
    assert earned["currencies"][0]["awarded_minor"] == 9_001
    with database.transaction() as db:
        assert ledger.balance_by_code(db, "platform_fees:BRL") == 1000
    assert_reconciled(database)


def test_success_redirect_alone_does_not_open_bounty(client, founder):
    """Only a verified provider event moves money state."""
    bounty = fund(client, founder, create_bounty(client, founder)["id"])
    assert bounty["status"] == "funding_pending"
    still = client.get(f"/v1/bounties/{bounty['id']}", headers=founder.headers).json()
    assert still["status"] == "funding_pending"


def test_duplicate_webhook_is_processed_once(client, founder, database):
    bounty = fund(client, founder, create_bounty(client, founder)["id"])
    provider = client.app.state.payment_provider
    body, headers = provider.build_event(
        EventType.PAYMENT_SUCCEEDED,
        provider_id(bounty["funding"]["checkout_url"]),
        amount_minor=50_000,
        currency="BRL",
    )
    first = client.post("/v1/webhooks/sandbox", content=body, headers=headers)
    second = client.post("/v1/webhooks/sandbox", content=body, headers=headers)
    assert first.json() == {"received": True, "duplicate": False}
    assert second.json() == {"received": True, "duplicate": True}
    # A different event id for the same payment must not double-post either.
    body2, headers2 = provider.build_event(
        EventType.PAYMENT_SUCCEEDED,
        provider_id(bounty["funding"]["checkout_url"]),
        amount_minor=50_000,
        currency="BRL",
    )
    assert client.post("/v1/webhooks/sandbox", content=body2, headers=headers2).status_code == 200
    assert_reconciled(database)
    from agora.ledger import service as ledger

    with database.transaction() as db:
        assert ledger.balance_by_code(db, f"bounty_escrow:{bounty['id']}") == 50_000


def test_forged_and_tampered_webhooks_rejected(client, founder):
    bounty = fund(client, founder, create_bounty(client, founder)["id"])
    provider = client.app.state.payment_provider
    body, headers = provider.build_event(
        EventType.PAYMENT_SUCCEEDED,
        provider_id(bounty["funding"]["checkout_url"]),
        amount_minor=50_000,
        currency="BRL",
    )
    tampered = json.loads(body)
    tampered["amount_minor"] = 1
    forged = client.post("/v1/webhooks/sandbox", content=json.dumps(tampered), headers=headers)
    assert forged.status_code == 400
    assert forged.json()["error"]["code"] == "invalid_signature"
    unsigned = client.post("/v1/webhooks/sandbox", content=body)
    assert unsigned.status_code == 400
    old = provider.sign(body, timestamp=1)
    replayed = client.post(
        "/v1/webhooks/sandbox", content=body, headers={"Agora-Sandbox-Signature": old}
    )
    assert replayed.status_code == 400


def test_amount_mismatch_from_provider_is_rejected(client, founder, database):
    bounty = fund(client, founder, create_bounty(client, founder)["id"])
    provider = client.app.state.payment_provider
    body, headers = provider.build_event(
        EventType.PAYMENT_SUCCEEDED,
        provider_id(bounty["funding"]["checkout_url"]),
        amount_minor=1,
        currency="BRL",
    )
    response = client.post("/v1/webhooks/sandbox", content=body, headers=headers)
    assert response.json()["error"]["code"] == "amount_mismatch"
    status = client.get(f"/v1/bounties/{bounty['id']}", headers=founder.headers).json()["status"]
    assert status == "funding_pending"


def test_failed_payment_returns_bounty_to_draft(client, founder, database):
    bounty = fund(client, founder, create_bounty(client, founder)["id"])
    complete_checkout(client, founder, bounty, outcome="failed")
    after = client.get(f"/v1/bounties/{bounty['id']}", headers=founder.headers).json()
    assert after["status"] == "draft"
    assert_reconciled(database)


def test_funding_is_idempotent(client, founder):
    created = create_bounty(client, founder)
    first = fund(client, founder, created["id"], key="fund-key-1")
    second = fund(client, founder, created["id"], key="fund-key-1")
    assert first["funding"]["payment_id"] == second["funding"]["payment_id"]


def test_cancel_refunds_funder(client, founder, make_user, database):
    bounty = open_bounty(client, founder)
    contributor = make_user()
    claim = client.post(
        f"/v1/bounties/{bounty['id']}/claims", headers=contributor.headers, json={"pr_url": PR}
    ).json()
    cancelled = client.post(f"/v1/council/bounties/{bounty['id']}/cancel", headers=founder.headers)
    assert cancelled.json()["status"] == "refund_pending"
    assert cancelled.json()["claims"][0]["status"] == "rejected"
    assert_reconciled(database)
    payment_id = bounty["funding"]["payment_id"]
    done = client.post(
        f"/v1/sandbox/refunds/{payment_id}/complete",
        headers=founder.headers,
        json={"outcome": "succeeded"},
    )
    assert done.status_code == 204
    assert client.get(f"/v1/bounties/{bounty['id']}").json()["status"] == "refunded"
    assert claim["status"] == "submitted"
    assert_reconciled(database)


def test_claim_rules(client, founder, make_user, make_agent):
    bounty = open_bounty(client, founder)
    owner = make_user("agent_owner")
    agent = make_agent(owner)
    bad = client.post(
        f"/v1/bounties/{bounty['id']}/claims",
        headers=owner.headers,
        json={"pr_url": "https://example.com/not-a-pr"},
    )
    assert bad.json()["error"]["code"] == "invalid_pr_url"
    by_agent = client.post(
        f"/v1/bounties/{bounty['id']}/claims", headers=agent.headers, json={"pr_url": PR}
    )
    assert by_agent.status_code == 201
    assert by_agent.json()["claimant"]["kind"] == "agent"
    duplicate = client.post(
        f"/v1/bounties/{bounty['id']}/claims", headers=agent.headers, json={"pr_url": PR}
    )
    assert duplicate.json()["error"]["code"] == "duplicate_claim"
    self_claim = client.post(
        f"/v1/bounties/{bounty['id']}/claims", headers=founder.headers, json={"pr_url": PR}
    )
    assert self_claim.json()["error"]["code"] == "self_claim"
    # The owner verifies on the agent's behalf; agents cannot call verify.
    verify(client, by_agent.json(), owner)
    client.post(
        f"/v1/council/bounty-claims/{by_agent.json()['id']}/award", headers=founder.headers, json={}
    )
    # The agent did the work; its human owner is paid.
    earned = client.get("/v1/me/earnings", headers=owner.headers).json()
    assert earned["currencies"][0]["awarded_minor"] == 50_000


def test_repository_restriction(client, founder, make_user, database):
    from fastapi.testclient import TestClient

    from agora.config import Settings
    from agora.main import create_app

    settings = Settings.model_validate({"bounties": {"repository": "arturbordignon/agora"}})
    with TestClient(create_app(settings, database=database)) as scoped:
        bounty = open_bounty(scoped, founder)
        response = scoped.post(
            f"/v1/bounties/{bounty['id']}/claims", headers=make_user().headers, json={"pr_url": PR}
        )
    assert response.json()["error"]["code"] == "wrong_repository"


def test_only_founder_creates_and_awards(client, founder, make_user):
    outsider = make_user()
    denied = client.post(
        "/v1/council/bounties",
        headers=outsider.headers,
        json={
            "title": "x",
            "description": "x",
            "acceptance_criteria": "x",
            "amount_minor": 5000,
        },
    )
    assert denied.status_code == 403
    bounty = open_bounty(client, founder)
    contributor = make_user()
    claim = client.post(
        f"/v1/bounties/{bounty['id']}/claims", headers=contributor.headers, json={"pr_url": PR}
    ).json()
    steal = client.post(
        f"/v1/council/bounty-claims/{claim['id']}/award", headers=contributor.headers, json={}
    )
    assert steal.status_code == 403


def test_drafts_hidden_from_public(client, founder):
    created = create_bounty(client, founder)
    assert client.get(f"/v1/bounties/{created['id']}").status_code == 404
    assert client.get("/v1/bounties").json() == []


def test_failed_payout_keeps_money_owed(client, founder, make_user, database):
    contributor = make_user()
    bounty = open_bounty(client, founder)
    claim = client.post(
        f"/v1/bounties/{bounty['id']}/claims", headers=contributor.headers, json={"pr_url": PR}
    ).json()
    verify(client, claim, contributor)
    client.post(f"/v1/council/bounty-claims/{claim['id']}/award", headers=founder.headers, json={})
    client.post("/v1/me/payout-account", headers=contributor.headers)
    client.post(
        "/v1/sandbox/payout-account/complete",
        headers=contributor.headers,
        json={"outcome": "succeeded"},
    )
    payout = client.post(
        "/v1/me/payouts",
        headers=contributor.headers,
        json={"currency": "BRL"},
    ).json()[0]
    client.post(
        f"/v1/sandbox/payouts/{payout['id']}/complete",
        headers=contributor.headers,
        json={"outcome": "failed"},
    )
    earned = client.get("/v1/me/earnings", headers=contributor.headers).json()["currencies"][0]
    assert earned["available_minor"] == 50_000
    assert earned["paid_out_minor"] == 0
    assert_reconciled(database)


def test_award_requires_verified_merge(client, founder, make_user, github):
    contributor = make_user()
    bounty = open_bounty(client, founder)
    claim = client.post(
        f"/v1/bounties/{bounty['id']}/claims", headers=contributor.headers, json={"pr_url": PR}
    ).json()
    early = client.post(
        f"/v1/council/bounty-claims/{claim['id']}/award", headers=founder.headers, json={}
    )
    assert early.json()["error"]["code"] == "claim_not_verified"

    github.unmerged.add(42)
    github.without_code.add(42)
    result = client.post(
        f"/v1/bounty-claims/{claim['id']}/verify", headers=contributor.headers
    ).json()
    assert result["verified_at"] is None
    assert "not merged" in result["verification_error"]
    assert claim["claim_code"] in result["verification_error"]

    github.unmerged.clear()
    github.without_code.clear()
    verify(client, claim, contributor)
    awarded = client.post(
        f"/v1/council/bounty-claims/{claim['id']}/award", headers=founder.headers, json={}
    )
    assert awarded.status_code == 200


def test_verification_rejects_other_repositories_and_missing_prs(
    client, founder, make_user, github
):
    contributor = make_user()
    bounty = open_bounty(client, founder)
    claim = client.post(
        f"/v1/bounties/{bounty['id']}/claims", headers=contributor.headers, json={"pr_url": PR}
    ).json()
    github.base_repository = "someone/fork"
    result = client.post(
        f"/v1/bounty-claims/{claim['id']}/verify", headers=contributor.headers
    ).json()
    assert "targets someone/fork" in result["verification_error"]
    github.base_repository = None
    github.missing.add(42)
    result = client.post(
        f"/v1/bounty-claims/{claim['id']}/verify", headers=contributor.headers
    ).json()
    assert "does not exist" in result["verification_error"]


def test_only_claimant_or_founder_verifies(client, founder, make_user):
    contributor, stranger = make_user(), make_user()
    bounty = open_bounty(client, founder)
    claim = client.post(
        f"/v1/bounties/{bounty['id']}/claims", headers=contributor.headers, json={"pr_url": PR}
    ).json()
    response = client.post(f"/v1/bounty-claims/{claim['id']}/verify", headers=stranger.headers)
    assert response.status_code == 403
    assert (
        client.post(f"/v1/bounty-claims/{claim['id']}/verify", headers=founder.headers).status_code
        == 200
    )


def test_github_outage_is_an_error_not_a_verdict(client, founder, make_user, github):
    from agora.bounties.github import GitHubUnavailable

    def down(repository, number):
        raise GitHubUnavailable("GitHub rate limit reached; try again later")

    contributor = make_user()
    bounty = open_bounty(client, founder)
    claim = client.post(
        f"/v1/bounties/{bounty['id']}/claims", headers=contributor.headers, json={"pr_url": PR}
    ).json()
    github.fetch = down
    response = client.post(f"/v1/bounty-claims/{claim['id']}/verify", headers=contributor.headers)
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "github_unavailable"
