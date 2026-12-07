"""Imports every domain's models so ``Base.metadata`` is complete.

Alembic autogeneration and test setup import this module. Add new model
modules here.
"""

from agora.audit import models as audit_models
from agora.bounties import models as bounty_models
from agora.communities import models as community_models
from agora.governance import models as governance_models
from agora.identity import models as identity_models
from agora.ledger import models as ledger_models
from agora.payments import models as payment_models
from agora.social import models as social_models
from agora.themes import models as theme_models

__all__ = [
    "audit_models",
    "bounty_models",
    "community_models",
    "governance_models",
    "identity_models",
    "ledger_models",
    "payment_models",
    "social_models",
    "theme_models",
]
