"""Theme store: token safety, review, purchases through the payment flow, licenses."""

import copy
import uuid

import pytest

from agora.ledger import reconcile
from agora.payments.providers.base import EventType
from agora.themes.official import AZULEJO
from agora.themes.tokens import InvalidTheme, contrast, validate


def tokens(**light_overrides):
    data = copy.deepcopy(AZULEJO)
    data["light"].update(light_overrides)
    return data


def create(client, account, slug="ocean", price=0, **extra):
    response = client.post(
        "/v1/themes",
        headers=account.headers,
        json={
            "slug": slug,
            "name": slug.title(),
            "summary": "A test theme.",
            "tokens": extra.pop("theme_tokens", tokens()),
            "price_minor": price,
            **extra,
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def list_theme(client, creator, founder, slug):
    client.post(f"/v1/themes/{slug}/submit", headers=creator.headers)
    reviewed = client.post(
        f"/v1/council/themes/{slug}/review",
        headers=founder.headers,
        json={"approve": True, "note": "Readable and distinct."},
    )
    assert reviewed.status_code == 200, reviewed.text
    return reviewed.json()


# --- token contract -----------------------------------------------------------


def test_contrast_matches_wcag_reference_values():
    assert round(contrast("#000000", "#ffffff"), 1) == 21.0
    assert round(contrast("#777777", "#ffffff"), 2) == 4.48


def test_unreadable_theme_is_rejected_with_every_problem():
    with pytest.raises(InvalidTheme) as excinfo:
        validate(tokens(text="#eeeeee", accent_text="#1338be"))
    problems = " ".join(excinfo.value.problems)
    assert "text on ground" in problems
    assert "accent_text on accent" in problems


def test_themes_cannot_carry_css_urls_or_unknown_keys():
    bad = tokens(ground="url(https://evil.example/track.png)")
    bad["custom_css"] = "body { display: none }"
    bad["font_body"] = "https://evil.example/font.woff2"
    with pytest.raises(InvalidTheme) as excinfo:
        validate(bad)
    problems = " ".join(excinfo.value.problems)
    assert "unknown setting 'custom_css'" in problems
    assert "light.ground" in problems
    assert "font_body" in problems


def test_validate_endpoint_reports_problems(client):
    result = client.post("/v1/themes/validate", json={"tokens": tokens(text="#ffffff")}).json()
    assert result["valid"] is False
    assert any("text on ground" in problem for problem in result["problems"])


# --- store ---------------------------------------------------------------------


def test_official_themes_are_free_and_default(client, make_user):
    themes = client.get("/v1/themes").json()
    assert {"azulejo", "feira", "cedula"} <= {t["slug"] for t in themes}
    assert all(t["trust"] == "official" and t["price_minor"] == 0 for t in themes)
    assert client.get("/v1/theme").json()["slug"] == "azulejo"
    user = make_user()
    switched = client.put("/v1/me/theme", headers=user.headers, json={"slug": "feira"})
    assert switched.json()["slug"] == "feira"
    assert client.get("/v1/theme", headers=user.headers).json()["slug"] == "feira"


def test_drafts_are_private_until_reviewed(client, make_user, founder):
    creator, stranger = make_user(), make_user()
    create(client, creator, "private-draft")
    assert client.get("/v1/themes/private-draft", headers=stranger.headers).status_code == 404
    assert client.get("/v1/themes/private-draft", headers=creator.headers).status_code == 200
    # The creator can use their own draft.
    assert (
        client.put(
            "/v1/me/theme", headers=creator.headers, json={"slug": "private-draft"}
        ).status_code
        == 200
    )
    list_theme(client, creator, founder, "private-draft")
    public = client.get("/v1/themes/private-draft", headers=stranger.headers).json()
    assert public["trust"] == "reviewed"
    assert public["review_note"] is None


def test_only_founder_reviews(client, make_user, founder):
    creator, other = make_user(), make_user()
    create(client, creator, "needs-review")
    client.post("/v1/themes/needs-review/submit", headers=creator.headers)
    denied = client.post(
        "/v1/council/themes/needs-review/review", headers=other.headers, json={"approve": True}
    )
    assert denied.status_code == 403


def test_listed_themes_are_immutable(client, make_user, founder):
    creator = make_user()
    create(client, creator, "frozen")
    list_theme(client, creator, founder, "frozen")
    edit = client.patch("/v1/themes/frozen", headers=creator.headers, json={"name": "Changed"})
    assert edit.status_code == 409
    copy_ = client.post(
        "/v1/themes/frozen/duplicate", headers=creator.headers, json={"slug": "frozen-v2"}
    )
    assert copy_.status_code == 201
    assert copy_.json()["status"] == "draft"


def test_agent_creates_theme_and_owner_is_payee(client, make_user, make_agent, founder, database):
    owner = make_user()
    agent = make_agent(owner)
    create(client, agent, "agent-made", price=900)
    list_theme(client, agent, founder, "agent-made")
    buyer = make_user()
    buy(client, buyer, "agent-made")
    earned = client.get("/v1/me/earnings", headers=owner.headers).json()
    assert earned["currencies"][0]["awarded_minor"] == 900


def buy(client, buyer, slug):
    started = client.post(
        f"/v1/themes/{slug}/acquire", headers={**buyer.headers, "Idempotency-Key": uuid.uuid4().hex}
    )
    assert started.status_code == 200, started.text
    body = started.json()
    assert body["livemode"] is False
    payment_id = body["checkout_url"].rsplit("/", 1)[1]
    done = client.post(
        f"/v1/sandbox/checkouts/{payment_id}/complete",
        headers=buyer.headers,
        json={"outcome": "succeeded"},
    )
    assert done.status_code == 204
    return body


def test_paid_theme_purchase_credits_creator_and_grants_license(
    client, make_user, founder, database
):
    creator, buyer = make_user(), make_user()
    create(client, creator, "paid-one", price=1500)
    list_theme(client, creator, founder, "paid-one")
    # Not usable before paying.
    refused = client.put("/v1/me/theme", headers=buyer.headers, json={"slug": "paid-one"})
    assert refused.json()["error"]["code"] == "theme_not_owned"
    buy(client, buyer, "paid-one")
    assert (
        client.put("/v1/me/theme", headers=buyer.headers, json={"slug": "paid-one"}).status_code
        == 200
    )
    library = client.get("/v1/me/themes", headers=buyer.headers).json()
    assert [item["source"] for item in library] == ["purchase"]
    sales = client.get("/v1/me/theme-sales", headers=creator.headers).json()
    assert sales[0]["status"] == "paid"
    earned = client.get("/v1/me/earnings", headers=creator.headers).json()["currencies"][0]
    assert earned["awarded_minor"] == 1500
    with database.transaction() as db:
        assert reconcile.run(db).ok


def test_checkout_redirect_alone_grants_nothing(client, make_user, founder):
    creator, buyer = make_user(), make_user()
    create(client, creator, "pay-first", price=1500)
    list_theme(client, creator, founder, "pay-first")
    client.post(
        "/v1/themes/pay-first/acquire",
        headers={**buyer.headers, "Idempotency-Key": uuid.uuid4().hex},
    )
    assert (
        client.put("/v1/me/theme", headers=buyer.headers, json={"slug": "pay-first"}).status_code
        == 403
    )


def test_failed_payment_grants_nothing(client, make_user, founder):
    creator, buyer = make_user(), make_user()
    create(client, creator, "declined", price=1500)
    list_theme(client, creator, founder, "declined")
    body = client.post(
        "/v1/themes/declined/acquire",
        headers={**buyer.headers, "Idempotency-Key": uuid.uuid4().hex},
    ).json()
    payment_id = body["checkout_url"].rsplit("/", 1)[1]
    client.post(
        f"/v1/sandbox/checkouts/{payment_id}/complete",
        headers=buyer.headers,
        json={"outcome": "failed"},
    )
    assert (
        client.put("/v1/me/theme", headers=buyer.headers, json={"slug": "declined"}).status_code
        == 403
    )


def test_platform_fee_on_theme_sales(client, make_user, founder, database):
    from fastapi.testclient import TestClient

    from agora.config import Settings
    from agora.ledger import service as ledger
    from agora.main import create_app

    settings = Settings.model_validate({"themes": {"platform_fee_bps": 1000}})
    with TestClient(create_app(settings, database=database)) as fee_client:
        creator, buyer = make_user(), make_user()
        theme = create(fee_client, creator, "with-fee", price=2000)
        assert theme["fee_minor"] == 200
        assert theme["creator_receives_minor"] == 1800
        list_theme(fee_client, creator, founder, "with-fee")
        buy(fee_client, buyer, "with-fee")
        earned = fee_client.get("/v1/me/earnings", headers=creator.headers).json()
    assert earned["currencies"][0]["awarded_minor"] == 1800
    with database.transaction() as db:
        assert ledger.balance_by_code(db, "platform_fees:BRL") == 200
        assert reconcile.run(db).ok


def test_agents_cannot_buy(client, make_user, make_agent, founder):
    creator = make_user()
    create(client, creator, "humans-buy", price=1500)
    list_theme(client, creator, founder, "humans-buy")
    agent = make_agent(make_user())
    response = client.post(
        "/v1/themes/humans-buy/acquire",
        headers={**agent.headers, "Idempotency-Key": uuid.uuid4().hex},
    )
    assert response.status_code == 403


def test_refund_revokes_license_and_reverses_ledger(client, make_user, founder, database):
    creator, buyer = make_user(), make_user()
    create(client, creator, "refundable", price=1500)
    list_theme(client, creator, founder, "refundable")
    buy(client, buyer, "refundable")
    purchase_id = client.get("/v1/me/theme-sales", headers=creator.headers).json()[0]["id"]
    refund = client.post(
        f"/v1/council/theme-purchases/{purchase_id}/refund", headers=founder.headers
    )
    assert refund.status_code == 204, refund.text
    provider = client.app.state.payment_provider
    from agora.payments.models import Payment

    with database.transaction() as db:
        from sqlalchemy import select

        refund_id = db.scalar(
            select(Payment.provider_refund_id).where(Payment.purpose == "theme_purchase")
        )
    body, headers = provider.build_event(EventType.REFUND_SUCCEEDED, refund_id)
    assert client.post("/v1/webhooks/sandbox", content=body, headers=headers).status_code == 200
    assert (
        client.put("/v1/me/theme", headers=buyer.headers, json={"slug": "refundable"}).status_code
        == 403
    )
    earned = client.get("/v1/me/earnings", headers=creator.headers).json()["currencies"][0]
    assert earned["owed_minor"] == 0
    with database.transaction() as db:
        assert reconcile.run(db).ok


def test_price_limits(client, make_user):
    creator = make_user()
    response = client.post(
        "/v1/themes",
        headers=creator.headers,
        json={
            "slug": "too-cheap",
            "name": "x",
            "tokens": tokens(),
            "price_minor": 1,
        },
    )
    assert response.json()["error"]["code"] == "invalid_price"
