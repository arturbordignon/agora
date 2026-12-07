import uuid

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from agora.errors import DomainError
from agora.ledger import service as ledger
from agora.ledger.models import AccountType, Side


def accounts(db, currency="BRL"):
    cash = ledger.account(
        db, f"test_cash:{uuid.uuid4()}", type=AccountType.ASSET, currency=currency
    )
    owed = ledger.account(
        db, f"test_owed:{uuid.uuid4()}", type=AccountType.LIABILITY, currency=currency
    )
    return cash, owed


def test_balanced_journal_and_balances(database):
    with database.transaction() as db:
        cash, owed = accounts(db)
        ledger.post(
            db,
            kind="t",
            memo="m",
            idempotency_key="k1",
            reference_type="test",
            reference_id="1",
            lines=[ledger.Line(cash, Side.DEBIT, 500), ledger.Line(owed, Side.CREDIT, 500)],
        )
        assert ledger.balance(db, cash) == 500
        assert ledger.balance(db, owed) == 500


def test_idempotent_posting(database):
    with database.transaction() as db:
        cash, owed = accounts(db)
        lines = [ledger.Line(cash, Side.DEBIT, 100), ledger.Line(owed, Side.CREDIT, 100)]
        first = ledger.post(
            db,
            kind="t",
            memo="m",
            idempotency_key="same",
            reference_type="t",
            reference_id="1",
            lines=lines,
        )
        second = ledger.post(
            db,
            kind="t",
            memo="m",
            idempotency_key="same",
            reference_type="t",
            reference_id="1",
            lines=lines,
        )
        assert first.id == second.id
        assert ledger.balance(db, cash) == 100


def test_unbalanced_journal_rejected_by_service(database):
    with pytest.raises(DomainError, match="balance"), database.transaction() as db:
        cash, owed = accounts(db)
        ledger.post(
            db,
            kind="t",
            memo="m",
            idempotency_key="bad",
            reference_type="t",
            reference_id="1",
            lines=[ledger.Line(cash, Side.DEBIT, 100), ledger.Line(owed, Side.CREDIT, 99)],
        )


def test_unbalanced_journal_rejected_by_database(database):
    """Even code that bypasses the service cannot commit an unbalanced journal."""
    with database.transaction() as db:
        cash, _ = accounts(db)
        cash_id = cash.id
    with pytest.raises(DBAPIError, match="does not balance"), database.transaction() as db:
        journal_id = uuid.uuid4()
        db.execute(
            text(
                "INSERT INTO ledger_journals (id, kind, memo, idempotency_key, reference_type, "
                "reference_id, created_at) VALUES (:id, 't', 'm', 'raw', 't', '1', now())"
            ),
            {"id": journal_id},
        )
        db.execute(
            text(
                "INSERT INTO ledger_lines "
                "(id, journal_id, account_id, side, amount_minor, currency) "
                "VALUES (gen_random_uuid(), :j, :a, 'debit', 100, 'BRL')"
            ),
            {"j": journal_id, "a": cash_id},
        )


def test_entries_cannot_be_edited(database):
    with database.transaction() as db:
        cash, owed = accounts(db)
        ledger.post(
            db,
            kind="t",
            memo="m",
            idempotency_key="k",
            reference_type="t",
            reference_id="1",
            lines=[ledger.Line(cash, Side.DEBIT, 100), ledger.Line(owed, Side.CREDIT, 100)],
        )
    with pytest.raises(DBAPIError, match="append-only"), database.transaction() as db:
        db.execute(text("UPDATE ledger_lines SET amount_minor = 1"))


def test_currency_mismatch_rejected(database):
    with pytest.raises(DomainError), database.transaction() as db:
        brl, _ = accounts(db, "BRL")
        _, usd = accounts(db, "USD")
        ledger.post(
            db,
            kind="t",
            memo="m",
            idempotency_key="fx",
            reference_type="t",
            reference_id="1",
            lines=[ledger.Line(brl, Side.DEBIT, 100), ledger.Line(usd, Side.CREDIT, 100)],
        )


def test_reversal_restores_balances(database):
    with database.transaction() as db:
        cash, owed = accounts(db)
        journal = ledger.post(
            db,
            kind="t",
            memo="m",
            idempotency_key="r",
            reference_type="t",
            reference_id="1",
            lines=[ledger.Line(cash, Side.DEBIT, 250), ledger.Line(owed, Side.CREDIT, 250)],
        )
        ledger.reverse(db, journal, memo="mistake")
        assert ledger.balance(db, cash) == 0
        assert ledger.balance(db, owed) == 0
        assert ledger.unbalanced_journals(db) == []


def test_failed_commit_is_never_reported_as_success(database, settings):
    """A transaction rejected at COMMIT must reach the client as an error."""
    from fastapi.testclient import TestClient

    from agora.dependencies import DbDep
    from agora.main import create_app

    app = create_app(settings, database=database)

    @app.post("/test/unbalanced")
    def unbalanced(db: DbDep) -> dict[str, bool]:
        cash, _ = accounts(db)
        journal_id = uuid.uuid4()
        db.execute(
            text(
                "INSERT INTO ledger_journals (id, kind, memo, idempotency_key, reference_type, "
                "reference_id, created_at) VALUES (:id, 't', 'm', 'commit-test', 't', '1', now())"
            ),
            {"id": journal_id},
        )
        db.execute(
            text(
                "INSERT INTO ledger_lines "
                "(id, journal_id, account_id, side, amount_minor, currency) "
                "VALUES (gen_random_uuid(), :j, :a, 'debit', 100, 'BRL')"
            ),
            {"j": journal_id, "a": cash.id},
        )
        return {"ok": True}

    with TestClient(app, raise_server_exceptions=False) as client:
        response = client.post("/test/unbalanced")
    assert response.status_code == 500
    with database.engine.connect() as connection:
        count = connection.execute(
            text("SELECT count(*) FROM ledger_journals WHERE idempotency_key = 'commit-test'")
        ).scalar_one()
    assert count == 0
