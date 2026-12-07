"""Engine and session lifecycle.

Request handlers receive a session from :func:`agora.dependencies.db_session`.
The session commits when the handler returns normally and rolls back on any
exception, so services never commit on their own: one request, one transaction.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager

from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session, sessionmaker

from agora.config import DatabaseSettings


class Database:
    def __init__(self, settings: DatabaseSettings) -> None:
        self.engine: Engine = create_engine(
            settings.url,
            pool_size=settings.pool_size,
            pool_pre_ping=True,
            echo=settings.echo,
        )
        self._factory = sessionmaker(self.engine, expire_on_commit=False)

    @contextmanager
    def transaction(self) -> Iterator[Session]:
        session = self._factory()
        try:
            yield session
            session.commit()
        except BaseException:
            session.rollback()
            raise
        finally:
            session.close()

    def dispose(self) -> None:
        self.engine.dispose()
