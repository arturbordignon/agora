"""Named ledger accounts used by AGORA's money flows.

provider:<provider>:<CUR>            asset      money held for AGORA at the payment provider
bounty_escrow:<bounty>               liability  funds committed to one bounty
contributor_payable:<user>:<CUR>     liability  awarded to a contributor, not yet paid out
platform_fees:<CUR>                  revenue    AGORA's fee on awarded bounties and theme sales
provider_fees:<CUR>                  expense    processing fees charged by the payment provider
"""

from __future__ import annotations

import uuid

from sqlalchemy.orm import Session

from agora.ledger import service
from agora.ledger.models import AccountType, LedgerAccount


def provider_clearing(db: Session, provider: str, currency: str) -> LedgerAccount:
    return service.account(
        db, f"provider:{provider}:{currency}", type=AccountType.ASSET, currency=currency
    )


def bounty_escrow(db: Session, bounty_id: uuid.UUID, currency: str) -> LedgerAccount:
    return service.account(
        db, f"bounty_escrow:{bounty_id}", type=AccountType.LIABILITY, currency=currency
    )


def contributor_payable_code(user_id: uuid.UUID, currency: str) -> str:
    return f"contributor_payable:{user_id}:{currency}"


def contributor_payable(db: Session, user_id: uuid.UUID, currency: str) -> LedgerAccount:
    return service.account(
        db,
        contributor_payable_code(user_id, currency),
        type=AccountType.LIABILITY,
        currency=currency,
        owner_user_id=user_id,
    )


def platform_fees(db: Session, currency: str) -> LedgerAccount:
    return service.account(
        db, f"platform_fees:{currency}", type=AccountType.REVENUE, currency=currency
    )


def provider_fees(db: Session, currency: str) -> LedgerAccount:
    return service.account(
        db, f"provider_fees:{currency}", type=AccountType.EXPENSE, currency=currency
    )
