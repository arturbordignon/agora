"""Reconciliation: does the ledger agree with provider records and bounty states?

Run from the Founder Console or ``agora ledger reconcile``. A failed check is a
signal to investigate, never to edit entries: fixes are corrective journals.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from agora.bounties.models import Bounty, BountyStatus
from agora.ledger import service as ledger
from agora.ledger.models import LedgerAccount
from agora.payments.models import EarningLot, Payment, PaymentStatus, Payout, PayoutStatus
from agora.payments.service import OWED_LOT_STATUSES

ESCROW_HELD = frozenset({BountyStatus.OPEN, BountyStatus.REFUND_PENDING})


@dataclass
class Check:
    name: str
    ok: bool
    problems: list[str] = field(default_factory=list)


@dataclass
class Report:
    checks: list[Check]

    @property
    def ok(self) -> bool:
        return all(check.ok for check in self.checks)


def _journals_balance(db: Session) -> Check:
    bad = ledger.unbalanced_journals(db)
    return Check("journals balance", not bad, [f"journal {j} is unbalanced" for j in bad])


def _provider_clearing(db: Session) -> Check:
    expected: dict[tuple[str, str], int] = defaultdict(int)
    for provider, currency, total in db.execute(
        select(Payment.provider, Payment.currency, func.sum(Payment.amount_minor))
        .where(Payment.status.in_([PaymentStatus.SUCCEEDED, PaymentStatus.REFUND_PENDING]))
        .group_by(Payment.provider, Payment.currency)
    ):
        expected[(provider, currency)] += int(total)
    # Provider fees leave the clearing account and are never returned, refunds included.
    for provider, currency, total in db.execute(
        select(Payment.provider, Payment.currency, func.sum(Payment.provider_fee_minor))
        .where(
            Payment.status.in_(
                [PaymentStatus.SUCCEEDED, PaymentStatus.REFUND_PENDING, PaymentStatus.REFUNDED]
            )
        )
        .group_by(Payment.provider, Payment.currency)
    ):
        expected[(provider, currency)] -= int(total or 0)
    for provider, currency, total in db.execute(
        select(Payout.provider, Payout.currency, func.sum(Payout.amount_minor))
        .where(Payout.status == PayoutStatus.PAID)
        .group_by(Payout.provider, Payout.currency)
    ):
        expected[(provider, currency)] -= int(total)
    clearing_accounts = db.scalars(
        select(LedgerAccount).where(LedgerAccount.code.startswith("provider:"))
    )
    actual = {}
    for account in clearing_accounts:
        _, provider, currency = account.code.split(":")
        actual[(provider, currency)] = ledger.balance(db, account)
    problems = []
    for provider, currency in sorted(set(expected) | set(actual)):
        in_ledger = actual.get((provider, currency), 0)
        in_records = expected.get((provider, currency), 0)
        if in_ledger != in_records:
            problems.append(f"{provider} {currency}: ledger {in_ledger} != records {in_records}")
    return Check("provider clearing matches payments and payouts", not problems, problems)


def _bounty_escrows(db: Session) -> Check:
    problems = []
    for bounty in db.scalars(select(Bounty)):
        held = ledger.balance_by_code(db, f"bounty_escrow:{bounty.id}")
        expected = bounty.amount_minor if bounty.status in ESCROW_HELD else 0
        if held != expected:
            problems.append(f"bounty {bounty.id} ({bounty.status}): escrow {held} != {expected}")
    return Check("bounty escrow matches bounty status", not problems, problems)


def _payables_cover_payouts(db: Session) -> Check:
    problems = []
    processing = db.execute(
        select(Payout.user_id, Payout.currency, func.sum(Payout.amount_minor))
        .where(Payout.status == PayoutStatus.PROCESSING)
        .group_by(Payout.user_id, Payout.currency)
    )
    for user_id, currency, total in processing:
        owed = ledger.balance_by_code(db, f"contributor_payable:{user_id}:{currency}")
        if int(total) > owed:
            problems.append(f"user {user_id} {currency}: payouts {total} exceed owed {owed}")
    return Check("processing payouts are covered by payables", not problems, problems)


def _lots_match_payables(db: Session) -> Check:
    owed_lots: dict[tuple[str, str], int] = defaultdict(int)
    for user_id, currency, total in db.execute(
        select(EarningLot.user_id, EarningLot.currency, func.sum(EarningLot.amount_minor))
        .where(EarningLot.status.in_(OWED_LOT_STATUSES))
        .group_by(EarningLot.user_id, EarningLot.currency)
    ):
        owed_lots[(str(user_id), currency)] = int(total)
    owed_ledger: dict[tuple[str, str], int] = {}
    for account in db.scalars(
        select(LedgerAccount).where(LedgerAccount.code.startswith("contributor_payable:"))
    ):
        _, owner, currency = account.code.split(":")
        owed_ledger[(owner, currency)] = ledger.balance(db, account)
    problems = [
        f"user {user} {currency}: ledger owes {owed_ledger.get(key, 0)}, "
        f"earnings add up to {owed_lots.get(key, 0)}"
        for key in sorted(set(owed_lots) | set(owed_ledger))
        for user, currency in [key]
        if owed_lots.get(key, 0) != owed_ledger.get(key, 0)
    ]
    return Check("earnings add up to what the ledger owes", not problems, problems)


def run(db: Session) -> Report:
    return Report(
        [
            _journals_balance(db),
            _provider_clearing(db),
            _bounty_escrows(db),
            _payables_cover_payouts(db),
            _lots_match_payables(db),
        ]
    )
