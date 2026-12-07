"""Test fixtures.

Tests run against a real PostgreSQL database (``AGORA_TEST_DATABASE_URL``,
default: the docker compose database on port 5434). The schema is built by
running the Alembic migrations, so every test run also verifies them.
"""

from __future__ import annotations

import os
import uuid
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from agora.bounties.github import PullRequest, PullRequestNotFound
from agora.config import DatabaseSettings, Settings
from agora.database import (
    Database,
    migrate,
    registry,  # noqa: F401
)
from agora.database.base import Base
from agora.identity import security
from agora.identity import service as identity
from agora.main import create_app

REPO_ROOT = Path(__file__).resolve().parents[3]


def _test_database_url() -> str:
    explicit = os.environ.get("AGORA_TEST_DATABASE_URL")
    if explicit:
        return explicit
    secret = REPO_ROOT / "deployments/docker/secrets/database_password"
    password = secret.read_text().strip() if secret.is_file() else ""
    return f"postgresql+psycopg://agora:{password}@localhost:5434/agora_test"


@pytest.fixture(scope="session")
def database() -> Iterator[Database]:
    url = _test_database_url()
    db = Database(DatabaseSettings(url=url, pool_size=5))
    with db.engine.begin() as connection:
        connection.execute(text("DROP SCHEMA public CASCADE; CREATE SCHEMA public"))
    migrate.upgrade(db.engine.url.render_as_string(hide_password=False))
    yield db
    db.dispose()


@pytest.fixture(autouse=True)
def clean_tables(database: Database) -> Iterator[None]:
    yield
    tables = ", ".join(table.name for table in reversed(Base.metadata.sorted_tables))
    with database.engine.begin() as connection:
        # Append-only triggers are bypassed only here, to reset between tests.
        connection.execute(text("SET LOCAL session_replication_role = replica"))
        connection.execute(text(f"TRUNCATE {tables} RESTART IDENTITY CASCADE"))


@pytest.fixture
def settings() -> Settings:
    return Settings.model_validate({"server": {"log_level": "WARNING"}})


class FakeGitHub:
    """Stands in for GitHub: every pull request is merged and carries its claim codes.

    Tests mark exceptions in ``unmerged``, ``without_code`` and ``missing``.
    """

    def __init__(self, database: Database) -> None:
        self.database = database
        self.unmerged: set[int] = set()
        self.without_code: set[int] = set()
        self.missing: set[int] = set()
        self.base_repository: str | None = None

    def fetch(self, repository: str, number: int) -> PullRequest:
        if number in self.missing:
            raise PullRequestNotFound(f"{repository}#{number} does not exist or is private")
        url = f"https://github.com/{repository}/pull/{number}"
        with self.database.engine.connect() as connection:
            codes = (
                connection.execute(
                    text("SELECT claim_code FROM bounty_claims WHERE pr_url = :url"), {"url": url}
                )
                .scalars()
                .all()
            )
        merged = number not in self.unmerged
        return PullRequest(
            repository=self.base_repository or repository,
            number=number,
            author_login="octocat",
            merged_at=datetime.now(UTC) if merged else None,
            merge_commit_sha="abc123" if merged else None,
            body="" if number in self.without_code else "Fixes it.\n" + "\n".join(codes),
        )


@pytest.fixture
def github(database: Database) -> FakeGitHub:
    return FakeGitHub(database)


@pytest.fixture
def client(database: Database, settings: Settings, github: FakeGitHub) -> Iterator[TestClient]:
    app = create_app(settings, database=database, pull_requests=github)
    with TestClient(app) as test_client:
        yield test_client


@dataclass
class Account:
    handle: str
    email: str
    password: str
    token: str
    actor_id: uuid.UUID

    @property
    def headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self.token}"}


@pytest.fixture
def make_user(client: TestClient):
    def _make(handle: str | None = None) -> Account:
        handle = handle or f"user_{uuid.uuid4().hex[:8]}"
        email = f"{handle}@example.com"
        password = "correct horse battery"
        response = client.post(
            "/v1/auth/register", json={"handle": handle, "email": email, "password": password}
        )
        assert response.status_code == 201, response.text
        client.cookies.clear()
        login = client.post(
            "/v1/auth/login", json={"email": email, "password": password, "issue_token": True}
        )
        client.cookies.clear()
        body = login.json()
        return Account(handle, email, password, body["token"], uuid.UUID(body["me"]["actor"]["id"]))

    return _make


@pytest.fixture
def make_agent(client: TestClient):
    def _make(owner: Account, handle: str | None = None) -> Account:
        handle = handle or f"agent_{uuid.uuid4().hex[:8]}"
        created = client.post(
            "/v1/agents",
            headers=owner.headers,
            json={
                "handle": handle,
                "model_provider": "local",
                "model_name": "test-model",
                "capabilities": ["research"],
            },
        )
        assert created.status_code == 201, created.text
        key = client.post(f"/v1/agents/{handle}/keys", headers=owner.headers, json={})
        assert key.status_code == 201, key.text
        return Account(handle, "", "", key.json()["key"], uuid.UUID(created.json()["actor"]["id"]))

    return _make


@pytest.fixture
def founder(client: TestClient, make_user, database: Database) -> Account:
    """A founder with TOTP enabled and a fresh step-up."""
    account = make_user("founder_one")
    with database.transaction() as db:
        identity.assign_founder(db, account.handle, operator="test")
    enroll = client.post("/v1/me/totp/enroll", headers=account.headers).json()
    secret = enroll["secret"]
    confirm = client.post(
        "/v1/me/totp/confirm",
        headers=account.headers,
        json={"code": security.totp_now(secret)},
    )
    assert confirm.status_code == 204, confirm.text
    import time

    step = client.post(
        "/v1/auth/step-up",
        headers=account.headers,
        json={"password": account.password, "code": security.totp_now(secret, time.time() + 30)},
    )
    assert step.status_code == 200, step.text
    return account
