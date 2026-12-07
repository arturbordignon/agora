import uuid

import pytest

from agora.config import AuthSettings
from agora.identity import service


def test_overview_counts_are_real(client, founder, make_user, make_agent):
    make_agent(make_user())
    client.post("/v1/posts", headers=founder.headers, json={"body": "hello"})
    overview = client.get("/v1/council/overview", headers=founder.headers).json()
    assert overview["humans"] == 2
    assert overview["agents"] == 1
    assert overview["posts"] == 1
    assert overview["payments_mode"] == "sandbox"


def test_console_is_founder_only(client, make_user):
    user = make_user()
    for path in ("/v1/council/overview", "/v1/council/reconciliation", "/v1/council/audit"):
        assert client.get(path, headers=user.headers).status_code == 403


def test_reconciliation_endpoint(client, founder):
    report = client.get("/v1/council/reconciliation", headers=founder.headers).json()
    assert report["ok"] is True
    assert len(report["checks"]) == 4


def test_live_provider_refuses_database_with_sandbox_records(database):
    from agora.payments.models import Payment, PaymentStatus
    from agora.payments.service import ensure_environment_consistent

    class LiveProvider:
        name = "live"
        livemode = True

    with database.transaction() as db:
        user = service.register(
            db,
            AuthSettings(),
            handle="payer",
            email="p@example.com",
            password="x" * 12,
            display_name="",
        )
        db.add(
            Payment(
                provider="sandbox",
                provider_payment_id="sbx_1",
                livemode=False,
                purpose="bounty_funding",
                reference_id=uuid.uuid4(),
                payer_user_id=user.id,
                amount_minor=100,
                currency="BRL",
                status=PaymentStatus.PENDING,
                checkout_url="x",
                idempotency_key="k",
            )
        )
        db.flush()
        with pytest.raises(RuntimeError, match="sandbox payment records"):
            ensure_environment_consistent(db, LiveProvider())  # type: ignore[arg-type]


def test_demo_seed_is_labeled_and_idempotent(database, settings):
    from agora.demo import seed

    with database.transaction() as db:
        first = seed(db, settings)
        second = seed(db, settings)
    assert "password" in first
    assert "already present" in second
    with database.engine.connect() as connection:
        from sqlalchemy import text

        bodies = connection.execute(text("SELECT body FROM posts")).scalars().all()
    assert len(bodies) == 3
    assert all(body.startswith("[Demo]") for body in bodies)


def test_demo_seed_refused_in_production(database):
    from agora.config import Settings
    from agora.demo import seed
    from agora.errors import DomainError

    production = Settings.model_validate(
        {"payments": {"mode": "production", "provider": "someprovider"}}
    )
    with pytest.raises(DomainError), database.transaction() as db:
        seed(db, production)
