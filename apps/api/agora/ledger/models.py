"""Double-entry ledger.

* ``ledger_accounts``: one row per account per currency.
* ``ledger_journals``: one row per business event (funding, award, payout...).
* ``ledger_lines``: debit and credit lines of a journal, positive amounts in
  minor units (centavos, cents).

Database triggers (see the migration) make journals and lines append-only and
reject, at commit time, any journal whose debits and credits differ. Mistakes
are fixed with a reversing journal, never by editing history.
"""

from __future__ import annotations

import uuid
from enum import StrEnum

from sqlalchemy import BigInteger, CheckConstraint, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from agora.database.base import Base, TimestampMixin, new_id
from agora.identity.models import enum_column


class AccountType(StrEnum):
    ASSET = "asset"
    LIABILITY = "liability"
    REVENUE = "revenue"
    EXPENSE = "expense"


class Side(StrEnum):
    DEBIT = "debit"
    CREDIT = "credit"


class LedgerAccount(TimestampMixin, Base):
    __tablename__ = "ledger_accounts"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=new_id)
    code: Mapped[str] = mapped_column(String(120), unique=True)
    type: Mapped[AccountType] = mapped_column(enum_column(AccountType, "ledger_account_type"))
    currency: Mapped[str] = mapped_column(String(3))
    owner_user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"), index=True)


class LedgerJournal(TimestampMixin, Base):
    __tablename__ = "ledger_journals"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=new_id)
    kind: Mapped[str] = mapped_column(String(60), index=True)
    memo: Mapped[str] = mapped_column(String(500))
    # One journal per business event: retries cannot post twice.
    idempotency_key: Mapped[str] = mapped_column(String(200), unique=True)
    reference_type: Mapped[str] = mapped_column(String(40))
    reference_id: Mapped[str] = mapped_column(String(64), index=True)
    reverses_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("ledger_journals.id"))

    lines: Mapped[list[LedgerLine]] = relationship(lazy="selectin", back_populates="journal")


class LedgerLine(Base):
    __tablename__ = "ledger_lines"
    __table_args__ = (CheckConstraint("amount_minor > 0", name="positive_amount"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=new_id)
    journal_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("ledger_journals.id"), index=True)
    account_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("ledger_accounts.id"), index=True)
    side: Mapped[Side] = mapped_column(enum_column(Side, "ledger_side"))
    amount_minor: Mapped[int] = mapped_column(BigInteger)
    currency: Mapped[str] = mapped_column(String(3))

    journal: Mapped[LedgerJournal] = relationship(back_populates="lines")
    account: Mapped[LedgerAccount] = relationship(lazy="joined")
