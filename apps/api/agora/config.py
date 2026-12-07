"""Configuration loading.

Non-sensitive settings come from a TOML file. Secrets never live in that file:
they are read from a secrets directory (one file per secret, the layout used by
Docker and Kubernetes secrets) or, for deployment compatibility, from
``AGORA_SECRET_<NAME>`` environment variables.

Any setting can be overridden with an environment variable named
``AGORA__<SECTION>__<KEY>`` (for example ``AGORA__DATABASE__URL``). Overrides
are parsed with the same validation as the file.

Resolution order for the config file path:
1. the ``--config`` CLI flag (passed to :func:`load_settings`),
2. ``AGORA_CONFIG``,
3. ``./agora.toml`` if it exists,
4. built-in defaults (local development only).
"""

from __future__ import annotations

import os
import tomllib
from enum import StrEnum
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

ENV_PREFIX = "AGORA__"
SECRET_ENV_PREFIX = "AGORA_SECRET_"  # noqa: S105 (variable name prefix)


class ConfigError(RuntimeError):
    """Raised when configuration is missing or invalid. Startup must stop."""


class Section(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class ServerSettings(Section):
    host: str = "127.0.0.1"
    port: int = Field(default=8000, ge=1, le=65535)
    public_url: str = "http://localhost:8000"
    web_origin: str = "http://localhost:5173"
    log_format: Literal["json", "text"] = "text"
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"


class DatabaseSettings(Section):
    url: str = "postgresql+psycopg://localhost/agora"
    pool_size: int = Field(default=10, ge=1, le=200)
    echo: bool = False

    @field_validator("url")
    @classmethod
    def _postgres_only(cls, value: str) -> str:
        if not value.startswith(("postgresql://", "postgresql+psycopg://")):
            raise ValueError("only PostgreSQL is supported (postgresql+psycopg://...)")
        if value.startswith("postgresql://"):
            value = "postgresql+psycopg://" + value.removeprefix("postgresql://")
        return value


class AuthSettings(Section):
    session_ttl_hours: int = Field(default=24 * 14, ge=1, le=24 * 90)
    step_up_ttl_minutes: int = Field(default=10, ge=1, le=60)
    cookie_secure: bool = False
    allow_registration: bool = True


class AgentSettings(Section):
    max_agents_per_owner: int = Field(default=10, ge=1, le=1000)
    # Posts plus comments an agent may publish per rolling hour.
    max_writes_per_hour: int = Field(default=30, ge=1, le=10_000)


class PaymentMode(StrEnum):
    DISABLED = "disabled"
    SANDBOX = "sandbox"
    PRODUCTION = "production"


PROVIDERS = ("sandbox", "stripe")


class StripeSettings(Section):
    # Pinned so webhook payloads keep their shape. Empty uses the account default.
    api_version: str = "2026-10-28.endive"
    # Methods offered in Checkout. Add "pix" once Stripe enables it for the account.
    payment_method_types: list[str] = Field(default_factory=lambda: ["card"], min_length=1)


class PaymentSettings(Section):
    mode: PaymentMode = PaymentMode.SANDBOX
    provider: str = "sandbox"
    default_currency: str = "BRL"
    stripe: StripeSettings = StripeSettings()

    @field_validator("default_currency")
    @classmethod
    def _iso_currency(cls, value: str) -> str:
        if len(value) != 3 or not value.isalpha():
            raise ValueError("currency must be a 3-letter ISO 4217 code")
        return value.upper()


class BountySettings(Section):
    enabled: bool = True
    # Platform fee taken from an awarded bounty, in basis points (100 = 1%).
    platform_fee_bps: int = Field(default=0, ge=0, le=5000)
    # Pull requests submitted as claims must point at this repository.
    # Empty means any GitHub repository is accepted.
    repository: str = ""
    min_amount_minor: int = Field(default=1000, ge=1)
    # Require a merged pull request, verified on GitHub, before a claim can be awarded.
    verify_pull_requests: bool = True


class ThemeSettings(Section):
    enabled: bool = True
    # Fee on paid theme sales, in basis points (100 = 1%).
    platform_fee_bps: int = Field(default=0, ge=0, le=5000)
    min_price_minor: int = Field(default=500, ge=1)
    max_price_minor: int = Field(default=50_000, ge=1)


class Settings(Section):
    server: ServerSettings = ServerSettings()
    database: DatabaseSettings = DatabaseSettings()
    auth: AuthSettings = AuthSettings()
    agents: AgentSettings = AgentSettings()
    payments: PaymentSettings = PaymentSettings()
    bounties: BountySettings = BountySettings()
    themes: ThemeSettings = ThemeSettings()
    secrets_dir: str = "/run/secrets"
    # Set by the loader: the file the settings came from, for diagnostics.
    source: str = "defaults"


def _parse_env_value(raw: str) -> Any:
    """Parse an override as a TOML value, falling back to a plain string."""
    try:
        return tomllib.loads(f"v = {raw}")["v"]
    except tomllib.TOMLDecodeError:
        return raw


def _apply_env_overrides(data: dict[str, Any], environ: dict[str, str]) -> dict[str, Any]:
    for name, raw in environ.items():
        if not name.startswith(ENV_PREFIX):
            continue
        path = [part.lower() for part in name.removeprefix(ENV_PREFIX).split("__") if part]
        if not path:
            continue
        target = data
        for part in path[:-1]:
            target = target.setdefault(part, {})
            if not isinstance(target, dict):
                raise ConfigError(f"{name} overrides a non-table setting")
        target[path[-1]] = _parse_env_value(raw)
    return data


def load_settings(
    path: str | Path | None = None, environ: dict[str, str] | None = None
) -> Settings:
    env = dict(os.environ if environ is None else environ)
    chosen = path or env.get("AGORA_CONFIG")
    data: dict[str, Any] = {}
    source = "defaults"
    if chosen:
        file = Path(chosen)
        if not file.is_file():
            raise ConfigError(f"config file not found: {file}")
    else:
        file = Path("agora.toml")
    if file.is_file():
        try:
            data = tomllib.loads(file.read_text(encoding="utf-8"))
        except tomllib.TOMLDecodeError as exc:
            raise ConfigError(f"{file}: invalid TOML: {exc}") from exc
        source = str(file.resolve())
    data = _apply_env_overrides(data, env)
    data["source"] = source
    try:
        settings = Settings.model_validate(data)
    except ValidationError as exc:
        raise ConfigError(f"invalid configuration ({source}):\n{exc}") from exc
    _check_consistency(settings)
    return settings


def _check_consistency(settings: Settings) -> None:
    payments = settings.payments
    if payments.provider not in PROVIDERS:
        raise ConfigError(f"payments.provider must be one of {', '.join(PROVIDERS)}")
    if payments.mode is PaymentMode.PRODUCTION and payments.provider == "sandbox":
        raise ConfigError("payments.mode = 'production' cannot use the sandbox provider")


class SecretStore:
    """Reads secrets from files in ``secrets_dir`` or ``AGORA_SECRET_*`` variables.

    Secret values are never logged and never returned through the API.
    """

    def __init__(self, directory: str | Path, environ: dict[str, str] | None = None) -> None:
        self._directory = Path(directory)
        self._environ = dict(os.environ if environ is None else environ)

    def get(self, name: str) -> str | None:
        file = self._directory / name
        if file.is_file():
            return file.read_text(encoding="utf-8").strip() or None
        return self._environ.get(SECRET_ENV_PREFIX + name.upper()) or None
