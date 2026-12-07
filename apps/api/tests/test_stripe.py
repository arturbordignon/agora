"""Stripe adapter: unit tests and the full money flow against a fake Stripe API.

The fake answers the endpoints AGORA calls with the shapes Stripe documents;
no network is used. Webhooks are signed exactly as Stripe signs them.
"""

import hashlib
import hmac
import json
import time
import uuid

import httpx
import pytest
from fastapi.testclient import TestClient

from agora.config import ConfigError, SecretStore, Settings
from agora.ledger import reconcile
from agora.main import create_app
from agora.payments.providers.base import EventType, WebhookVerificationError
from agora.payments.providers.registry import build_provider
from agora.payments.providers.stripe import StripeProvider, flatten

WEBHOOK_SECRET = "whsec_test_secret"


class FakeStripe:
    def __init__(self) -> None:
        self.requests: list[httpx.Request] = []
        self.counter = 0
        self.fee = 230
        self.fail_transfers = False

    def form(self, request: httpx.Request) -> dict[str, str]:
        return dict(httpx.QueryParams(request.content.decode()))

    def calls(self, method: str, path: str) -> list[httpx.Request]:
        return [r for r in self.requests if r.method == method and r.url.path == path]

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        self.counter += 1
        n = self.counter
        path = request.url.path
        if request.method == "POST" and path == "/v1/checkout/sessions":
            return httpx.Response(
                200,
                json={
                    "id": f"cs_test_{n}",
                    "url": f"https://checkout.stripe.com/c/pay/cs_test_{n}",
                },
            )
        if request.method == "GET" and path.startswith("/v1/checkout/sessions/"):
            session_id = path.rsplit("/", 1)[1]
            return httpx.Response(
                200,
                json={
                    "id": session_id,
                    "payment_intent": {
                        "id": f"pi_{session_id}",
                        "latest_charge": {
                            "id": f"ch_{session_id}",
                            "balance_transaction": {"fee": self.fee},
                        },
                    },
                },
            )
        if request.method == "POST" and path == "/v1/refunds":
            return httpx.Response(200, json={"id": f"re_{n}", "status": "pending"})
        if request.method == "POST" and path == "/v1/accounts":
            return httpx.Response(200, json={"id": f"acct_{n}"})
        if request.method == "POST" and path == "/v1/account_links":
            account = self.form(request)["account"]
            return httpx.Response(
                200, json={"url": f"https://connect.stripe.com/setup/{account}/{n}"}
            )
        if request.method == "POST" and path == "/v1/transfers":
            if self.fail_transfers:
                return httpx.Response(400, json={"error": {"message": "Insufficient funds"}})
            return httpx.Response(200, json={"id": f"tr_{n}"})
        return httpx.Response(404, json={"error": {"message": f"no fake for {path}"}})


CONNECT_SECRET = "whsec_connect_secret"


def make_provider(fake=None, key="sk_test_123", methods=None) -> StripeProvider:
    return StripeProvider(
        secret_key=key,
        webhook_secret=WEBHOOK_SECRET,
        connect_webhook_secret=CONNECT_SECRET,
        web_origin="http://localhost:5173",
        api_version="2026-10-28.endive",
        payment_method_types=methods or ["card"],
        transport=httpx.MockTransport(fake or FakeStripe()),
    )


def signed(event: dict, timestamp: int | None = None, secret: str = WEBHOOK_SECRET):
    body = json.dumps(event).encode()
    t = int(time.time()) if timestamp is None else timestamp
    signature = hmac.new(secret.encode(), f"{t}.".encode() + body, hashlib.sha256).hexdigest()
    return body, {"Stripe-Signature": f"t={t},v1={signature}"}


def event(kind: str, obj: dict, livemode: bool = False) -> dict:
    return {
        "id": f"evt_{uuid.uuid4().hex}",
        "type": kind,
        "livemode": livemode,
        "data": {"object": obj},
    }


# --- adapter units ------------------------------------------------------------


def test_flatten_matches_stripe_form_encoding():
    assert flatten({"a": {"b": [{"c": 1}, {"c": 2}]}, "d": True, "e": None, "f": ["x"]}) == {
        "a[b][0][c]": "1",
        "a[b][1][c]": "2",
        "d": "true",
        "f[0]": "x",
    }


def test_checkout_session_request():
    fake = FakeStripe()
    provider = make_provider(fake, methods=["card", "pix"])
    from agora.payments.providers.base import CheckoutRequest

    session = provider.create_checkout(
        CheckoutRequest(
            reference="bounty_funding:1",
            amount_minor=50_000,
            currency="BRL",
            description="AGORA bounty: Pix adapter",
            payer_email="f@example.com",
            idempotency_key="key-1",
            success_url="http://x/s",
            cancel_url="http://x/c",
        )
    )
    assert session.checkout_url.startswith("https://checkout.stripe.com/")
    request = fake.calls("POST", "/v1/checkout/sessions")[0]
    form = fake.form(request)
    assert form["mode"] == "payment"
    assert form["payment_method_types[0]"] == "card"
    assert form["payment_method_types[1]"] == "pix"
    assert form["line_items[0][price_data][currency]"] == "brl"
    assert form["line_items[0][price_data][unit_amount]"] == "50000"
    assert form["success_url"] == "http://x/s"
    assert request.headers["Idempotency-Key"] == "key-1"
    assert request.headers["Stripe-Version"] == "2026-10-28.endive"
    assert request.headers["Authorization"] == "Bearer sk_test_123"


def test_webhook_signature_checks():
    provider = make_provider()
    body, headers = signed(
        event(
            "checkout.session.completed",
            {"id": "cs_1", "payment_status": "paid", "amount_total": 100, "currency": "brl"},
        )
    )
    parsed = provider.verify_webhook(headers, body)
    assert parsed.type is EventType.PAYMENT_SUCCEEDED
    assert parsed.currency == "BRL"
    with pytest.raises(WebhookVerificationError):
        provider.verify_webhook(headers, body.replace(b"100", b"1"))
    old_body, old_headers = signed(event("refund.updated", {"id": "re_1"}), timestamp=1)
    with pytest.raises(WebhookVerificationError, match="tolerance"):
        provider.verify_webhook(old_headers, old_body)
    with pytest.raises(WebhookVerificationError):
        provider.verify_webhook({}, body)


def test_rotated_secret_signatures_are_accepted():
    provider = make_provider()
    body, headers = signed(event("refund.updated", {"id": "re_1", "status": "succeeded"}))
    _, other = signed(event("x", {}), secret="whsec_old")
    old_v1 = other["Stripe-Signature"].split("v1=")[1]
    headers["Stripe-Signature"] += f",v1={old_v1}"
    assert provider.verify_webhook(headers, body).type is EventType.REFUND_SUCCEEDED


def test_connect_endpoint_secret_is_accepted():
    body, headers = signed(
        event("account.updated", {"id": "acct_1", "capabilities": {"transfers": "active"}}),
        secret=CONNECT_SECRET,
    )
    assert make_provider().verify_webhook(headers, body).type is EventType.RECIPIENT_ACTIVE
    _, wrong = signed(event("x", {}), secret="whsec_unknown")
    with pytest.raises(WebhookVerificationError):
        make_provider().verify_webhook(wrong, body)


def test_live_events_rejected_by_test_keys():
    provider = make_provider()
    body, headers = signed(event("refund.updated", {"id": "re_1"}, livemode=True))
    with pytest.raises(WebhookVerificationError, match="mode"):
        provider.verify_webhook(headers, body)


@pytest.mark.parametrize(
    ("kind", "obj", "expected"),
    [
        ("checkout.session.completed", {"id": "cs", "payment_status": "unpaid"}, EventType.IGNORED),
        ("checkout.session.async_payment_succeeded", {"id": "cs"}, EventType.PAYMENT_SUCCEEDED),
        ("checkout.session.async_payment_failed", {"id": "cs"}, EventType.PAYMENT_FAILED),
        ("checkout.session.expired", {"id": "cs"}, EventType.PAYMENT_FAILED),
        ("refund.created", {"id": "re", "status": "pending"}, EventType.IGNORED),
        ("refund.created", {"id": "re", "status": "succeeded"}, EventType.REFUND_SUCCEEDED),
        ("refund.updated", {"id": "re", "status": "canceled"}, EventType.REFUND_FAILED),
        ("refund.failed", {"id": "re", "status": "pending"}, EventType.REFUND_FAILED),
        (
            "account.updated",
            {"id": "acct", "capabilities": {"transfers": "active"}},
            EventType.RECIPIENT_ACTIVE,
        ),
        (
            "account.updated",
            {"id": "acct", "capabilities": {"transfers": "pending"}},
            EventType.IGNORED,
        ),
        (
            "account.updated",
            {"id": "acct", "requirements": {"disabled_reason": "rejected.fraud"}},
            EventType.RECIPIENT_REJECTED,
        ),
        ("customer.created", {"id": "cus"}, EventType.IGNORED),
    ],
)
def test_event_mapping(kind, obj, expected):
    body, headers = signed(event(kind, obj))
    assert make_provider().verify_webhook(headers, body).type is expected


def test_registry_guards(tmp_path):
    (tmp_path / "stripe_secret_key").write_text("sk_live_abc")
    (tmp_path / "stripe_webhook_secret").write_text(WEBHOOK_SECRET)
    store = SecretStore(tmp_path, environ={})
    sandbox = Settings.model_validate({"payments": {"provider": "stripe"}})
    with pytest.raises(ConfigError, match="test keys"):
        build_provider(sandbox, store)
    (tmp_path / "stripe_secret_key").write_text("sk_test_abc")
    production = Settings.model_validate({"payments": {"provider": "stripe", "mode": "production"}})
    with pytest.raises(ConfigError, match="live keys"):
        build_provider(production, store)
    assert build_provider(sandbox, store).livemode is False
    with pytest.raises(ConfigError, match="stripe_secret_key"):
        build_provider(sandbox, SecretStore(tmp_path / "none", environ={}))


# --- the full flow through the API ---------------------------------------------

PR = "https://github.com/agora-dev/agora/pull/42"


@pytest.fixture
def stripe():
    return FakeStripe()


@pytest.fixture
def stripe_client(database, github, stripe):
    settings = Settings.model_validate(
        {"payments": {"provider": "stripe"}, "server": {"log_level": "WARNING"}}
    )
    app = create_app(
        settings, database=database, pull_requests=github, payment_provider=make_provider(stripe)
    )
    with TestClient(app) as client:
        yield client


def webhook(client, kind, obj):
    body, headers = signed(event(kind, obj))
    response = client.post("/v1/webhooks/stripe", content=body, headers=headers)
    assert response.status_code == 200, response.text
    return response.json()


def test_bounty_paid_out_through_stripe(stripe_client, stripe, founder, make_user, database):
    client = stripe_client
    contributor = make_user()
    created = client.post(
        "/v1/council/bounties",
        headers=founder.headers,
        json={
            "title": "Pix adapter",
            "description": "Build it.",
            "acceptance_criteria": "Tests pass.",
            "amount_minor": 50_000,
            "currency": "BRL",
        },
    ).json()
    funded = client.post(
        f"/v1/council/bounties/{created['id']}/fund",
        headers={**founder.headers, "Idempotency-Key": uuid.uuid4().hex},
    ).json()
    assert funded["funding"]["checkout_url"].startswith("https://checkout.stripe.com/")
    session_id = funded["funding"]["checkout_url"].rsplit("/", 1)[1]
    form = stripe.form(stripe.calls("POST", "/v1/checkout/sessions")[0])
    assert form["success_url"].endswith(f"/bounties/{created['id']}?checkout=success")

    # A browser returning from Checkout proves nothing; the signed event does.
    webhook(
        client,
        "checkout.session.completed",
        {"id": session_id, "payment_status": "paid", "amount_total": 50_000, "currency": "brl"},
    )
    bounty = client.get(f"/v1/bounties/{created['id']}").json()
    assert bounty["status"] == "open"
    assert bounty["funding"]["livemode"] is False

    claim = client.post(
        f"/v1/bounties/{created['id']}/claims", headers=contributor.headers, json={"pr_url": PR}
    ).json()
    client.post(f"/v1/bounty-claims/{claim['id']}/verify", headers=contributor.headers)
    client.post(f"/v1/council/bounty-claims/{claim['id']}/award", headers=founder.headers, json={})

    account = client.post("/v1/me/payout-account", headers=contributor.headers).json()
    assert account["onboarding_url"].startswith("https://connect.stripe.com/")
    acct_form = stripe.form(stripe.calls("POST", "/v1/accounts")[0])
    assert acct_form["controller[stripe_dashboard][type]"] == "express"
    assert acct_form["capabilities[transfers][requested]"] == "true"
    # Account links are single-use: continuing onboarding issues a fresh one.
    again = client.post("/v1/me/payout-account", headers=contributor.headers).json()
    assert again["onboarding_url"] != account["onboarding_url"]
    acct_id = stripe.form(stripe.calls("POST", "/v1/account_links")[0])["account"]
    webhook(client, "account.updated", {"id": acct_id, "capabilities": {"transfers": "active"}})

    payouts = client.post(
        "/v1/me/payouts", headers=contributor.headers, json={"currency": "BRL"}
    ).json()
    assert [p["status"] for p in payouts] == ["paid"]
    transfer = stripe.calls("POST", "/v1/transfers")[0]
    transfer_form = stripe.form(transfer)
    assert transfer_form["source_transaction"] == f"ch_{session_id}"
    assert transfer_form["destination"] == acct_id
    assert transfer_form["amount"] == "50000"
    assert transfer.headers["Idempotency-Key"].startswith("agora-lot-")

    earned = client.get("/v1/me/earnings", headers=contributor.headers).json()["currencies"][0]
    assert earned["paid_out_minor"] == 50_000
    assert earned["owed_minor"] == 0
    from agora.ledger import service as ledger

    with database.transaction() as db:
        assert ledger.balance_by_code(db, "provider_fees:BRL") == 230
        report = reconcile.run(db)
    assert report.ok, [c for c in report.checks if not c.ok]


def test_failed_transfer_keeps_money_and_retries_with_same_key(
    stripe_client, stripe, founder, make_user, database
):
    client = stripe_client
    creator, buyer = make_user(), make_user()
    from tests.test_themes import create, list_theme

    create(client, creator, "stripe-theme", price=1500)
    list_theme(client, creator, founder, "stripe-theme")
    started = client.post(
        "/v1/themes/stripe-theme/acquire",
        headers={**buyer.headers, "Idempotency-Key": uuid.uuid4().hex},
    ).json()
    session_id = started["checkout_url"].rsplit("/", 1)[1]
    webhook(
        client,
        "checkout.session.completed",
        {"id": session_id, "payment_status": "paid", "amount_total": 1500, "currency": "brl"},
    )
    client.post("/v1/me/payout-account", headers=creator.headers)
    acct_id = stripe.form(stripe.calls("POST", "/v1/account_links")[0])["account"]
    webhook(client, "account.updated", {"id": acct_id, "capabilities": {"transfers": "active"}})

    stripe.fail_transfers = True
    failed = client.post("/v1/me/payouts", headers=creator.headers, json={"currency": "BRL"})
    assert failed.status_code == 503
    assert "Insufficient funds" in failed.json()["error"]["message"]
    earned = client.get("/v1/me/earnings", headers=creator.headers).json()["currencies"][0]
    assert earned["available_minor"] == 1500

    stripe.fail_transfers = False
    client.post("/v1/me/payouts", headers=creator.headers, json={"currency": "BRL"})
    keys = [r.headers["Idempotency-Key"] for r in stripe.calls("POST", "/v1/transfers")]
    # The retry reuses the key, so Stripe would return the first transfer if it existed.
    assert keys[0] == keys[1]
    with database.transaction() as db:
        assert reconcile.run(db).ok


def test_theme_refund_through_stripe(stripe_client, stripe, founder, make_user, database):
    client = stripe_client
    creator, buyer = make_user(), make_user()
    from tests.test_themes import create, list_theme

    create(client, creator, "refund-me", price=1500)
    list_theme(client, creator, founder, "refund-me")
    started = client.post(
        "/v1/themes/refund-me/acquire",
        headers={**buyer.headers, "Idempotency-Key": uuid.uuid4().hex},
    ).json()
    session_id = started["checkout_url"].rsplit("/", 1)[1]
    webhook(
        client,
        "checkout.session.completed",
        {"id": session_id, "payment_status": "paid", "amount_total": 1500, "currency": "brl"},
    )
    purchase_id = client.get("/v1/me/theme-sales", headers=creator.headers).json()[0]["id"]
    assert (
        client.post(
            f"/v1/council/theme-purchases/{purchase_id}/refund", headers=founder.headers
        ).status_code
        == 204
    )
    refund_form = stripe.form(stripe.calls("POST", "/v1/refunds")[0])
    assert refund_form["charge"] == f"ch_{session_id}"
    # While the refund is pending the creator cannot pay this money out.
    earned = client.get("/v1/me/earnings", headers=creator.headers).json()["currencies"][0]
    assert earned["available_minor"] == 0
    refund_id = "re_" + str(stripe.counter)
    webhook(
        client,
        "refund.updated",
        {"id": refund_id, "status": "succeeded", "amount": 1500, "currency": "brl"},
    )
    assert (
        client.put("/v1/me/theme", headers=buyer.headers, json={"slug": "refund-me"}).status_code
        == 403
    )
    with database.transaction() as db:
        report = reconcile.run(db)
    assert report.ok, [c for c in report.checks if not c.ok]


def test_events_for_unknown_objects_are_acknowledged(stripe_client):
    result = webhook(
        stripe_client,
        "checkout.session.completed",
        {"id": "cs_not_ours", "payment_status": "paid", "amount_total": 1, "currency": "brl"},
    )
    assert result == {"received": True, "duplicate": False}
