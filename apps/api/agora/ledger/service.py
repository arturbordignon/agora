"""Posting journals and reading balances."""

from __future__ import annotations

import uuid
from collections import defaultdict
from dataclasses import dataclass

from sqlalchemy import case, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from agora.errors import DomainError
from agora.ledger.models import AccountType, LedgerAccount, LedgerJournal, LedgerLine, Side

# Accounts whose balance grows with debits; the others grow with credits.
DEBIT_NORMAL = frozenset({AccountType.ASSET, AccountType.EXPENSE})


@dataclass(frozen=True)
class Line:
    account: LedgerAccount
    side: Side
    amount_minor: int


def account(
    db: Session,
    code: str,
    *,
    type: AccountType,
    currency: str,
    owner_user_id: uuid.UUID | None = None,
) -> LedgerAccount:
    """Get or create an account. Concurrent creators converge on one row."""
    db.execute(
        insert(LedgerAccount)
        .values(
            id=uuid.uuid4(), code=code, type=type, currency=currency, owner_user_id=owner_user_id
        )
        .on_conflict_do_nothing(index_elements=["code"])
    )
    found = db.scalar(select(LedgerAccount).where(LedgerAccount.code == code))
    assert found is not None
    if found.type is not type or found.currency != currency:
        raise DomainError(f"ledger account {code} exists with a different type or currency")
    return found


def post(
    db: Session,
    *,
    kind: str,
    memo: str,
    idempotency_key: str,
    reference_type: str,
    reference_id: object,
    lines: list[Line],
    reverses_id: uuid.UUID | None = None,
) -> LedgerJournal:
    """Post a balanced journal, or return the one already posted for this key."""
    existing = db.scalar(
        select(LedgerJournal).where(LedgerJournal.idempotency_key == idempotency_key)
    )
    if existing is not None:
        return existing
    if len(lines) < 2:
        raise DomainError("a journal needs at least two lines")
    totals: dict[str, int] = defaultdict(int)
    for line in lines:
        if line.amount_minor <= 0:
            raise DomainError("ledger amounts must be positive")
        sign = 1 if line.side is Side.DEBIT else -1
        totals[line.account.currency] += sign * line.amount_minor
    if any(totals.values()):
        raise DomainError("journal does not balance", code="unbalanced_journal")
    journal = LedgerJournal(
        kind=kind,
        memo=memo,
        idempotency_key=idempotency_key,
        reference_type=reference_type,
        reference_id=str(reference_id),
        reverses_id=reverses_id,
    )
    db.add(journal)
    db.flush()
    for line in lines:
        db.add(
            LedgerLine(
                journal_id=journal.id,
                account_id=line.account.id,
                side=line.side,
                amount_minor=line.amount_minor,
                currency=line.account.currency,
            )
        )
    db.flush()
    return journal


def reverse(db: Session, journal: LedgerJournal, *, memo: str) -> LedgerJournal:
    """Post the mirror image of ``journal``. History is never edited."""
    return post(
        db,
        kind=f"{journal.kind}.reversal",
        memo=memo,
        idempotency_key=f"reversal:{journal.id}",
        reference_type=journal.reference_type,
        reference_id=journal.reference_id,
        reverses_id=journal.id,
        lines=[
            Line(
                line.account,
                Side.CREDIT if line.side is Side.DEBIT else Side.DEBIT,
                line.amount_minor,
            )
            for line in journal.lines
        ],
    )


def balance(db: Session, account: LedgerAccount) -> int:
    """Balance in minor units, positive in the account's normal direction."""
    debit = case((LedgerLine.side == Side.DEBIT, LedgerLine.amount_minor), else_=0)
    credit = case((LedgerLine.side == Side.CREDIT, LedgerLine.amount_minor), else_=0)
    debits, credits = db.execute(
        select(func.coalesce(func.sum(debit), 0), func.coalesce(func.sum(credit), 0)).where(
            LedgerLine.account_id == account.id
        )
    ).one()
    return int(debits - credits if account.type in DEBIT_NORMAL else credits - debits)


def balance_by_code(db: Session, code: str) -> int:
    found = db.scalar(select(LedgerAccount).where(LedgerAccount.code == code))
    return 0 if found is None else balance(db, found)


def unbalanced_journals(db: Session) -> list[uuid.UUID]:
    """Journals whose lines do not net to zero per currency. Must always be empty."""
    signed = case(
        (LedgerLine.side == Side.DEBIT, LedgerLine.amount_minor), else_=-LedgerLine.amount_minor
    )
    rows = db.execute(
        select(LedgerLine.journal_id)
        .group_by(LedgerLine.journal_id, LedgerLine.currency)
        .having(func.sum(signed) != 0)
    )
    return [row[0] for row in rows]
