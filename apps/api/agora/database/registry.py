"""Imports every domain's models so ``Base.metadata`` is complete.

Alembic autogeneration and test setup import this module. Add new model
modules here.
"""

from agora.audit import models as audit_models
from agora.communities import models as community_models
from agora.identity import models as identity_models
from agora.social import models as social_models

__all__ = ["audit_models", "community_models", "identity_models", "social_models"]
