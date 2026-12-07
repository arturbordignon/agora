"""Operator command line: ``agora <command>``.

Commands that grant platform roles exist only here, never in the HTTP API, so
holding the founder role requires access to the server itself.
"""

from __future__ import annotations

import argparse
import getpass
import sys
from typing import TYPE_CHECKING

from agora.config import ConfigError, SecretStore, Settings, load_settings

if TYPE_CHECKING:
    from agora.database import Database


def _settings(args: argparse.Namespace) -> Settings:
    try:
        return load_settings(args.config)
    except ConfigError as exc:
        print(f"error: {exc}", file=sys.stderr)
        raise SystemExit(2) from exc


def _database_url(settings: Settings) -> str:
    from agora.database import migrate

    password = SecretStore(settings.secrets_dir).get("database_password")
    return migrate.url_with_secret(settings.database.url, password)


def _database(settings: Settings) -> Database:
    from agora.database import Database

    return Database(settings.database, SecretStore(settings.secrets_dir).get("database_password"))


def cmd_serve(args: argparse.Namespace) -> None:
    import uvicorn

    from agora.main import create_app

    settings = _settings(args)
    uvicorn.run(
        create_app(settings),
        host=args.host or settings.server.host,
        port=args.port or settings.server.port,
        proxy_headers=True,
        log_config=None,
    )


def cmd_config_check(args: argparse.Namespace) -> None:
    settings = _settings(args)
    print(f"configuration OK (source: {settings.source})")
    print(f"payments.mode = {settings.payments.mode.value}")


def cmd_db_upgrade(args: argparse.Namespace) -> None:
    from agora.database import migrate

    migrate.upgrade(_database_url(_settings(args)), args.revision)


def cmd_db_revision(args: argparse.Namespace) -> None:
    from agora.database import migrate

    migrate.revision(_database_url(_settings(args)), args.message, autogenerate=not args.empty)


def cmd_founder(args: argparse.Namespace) -> None:
    from agora.errors import DomainError
    from agora.identity import service

    settings = _settings(args)
    db = _database(settings)
    operator = f"cli:{getpass.getuser()}"
    try:
        with db.transaction() as session:
            if args.founder_command == "show":
                founder = service.current_founder(session)
                print(f"@{founder.actor.handle}" if founder else "no founder assigned")
                return
            user = service.assign_founder(
                session, args.handle, operator=operator, transfer=args.founder_command == "transfer"
            )
            print(f"@{user.actor.handle} is now the founder (recorded in the audit log)")
    except DomainError as exc:
        print(f"error: {exc.message}", file=sys.stderr)
        raise SystemExit(1) from exc
    finally:
        db.dispose()


def cmd_ledger_reconcile(args: argparse.Namespace) -> None:
    from agora.ledger import reconcile

    db = _database(_settings(args))
    try:
        with db.transaction() as session:
            report = reconcile.run(session)
    finally:
        db.dispose()
    for check in report.checks:
        print(f"[{'ok' if check.ok else 'FAIL'}] {check.name}")
        for problem in check.problems:
            print(f"       {problem}")
    raise SystemExit(0 if report.ok else 1)


def cmd_openapi(args: argparse.Namespace) -> None:
    import json

    from agora.config import Settings
    from agora.main import create_app

    # Defaults are enough to describe the API; no database connection is opened.
    schema = create_app(Settings()).openapi()
    print(json.dumps(schema, indent=2, sort_keys=True))


def cmd_seed_demo(args: argparse.Namespace) -> None:
    from agora.demo import seed

    settings = _settings(args)
    db = _database(settings)
    try:
        with db.transaction() as session:
            print(seed(session, settings))
    finally:
        db.dispose()


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="agora", description="AGORA server and operator tools")
    parser.add_argument(
        "--config", help="path to agora.toml (default: $AGORA_CONFIG or ./agora.toml)"
    )
    commands = parser.add_subparsers(dest="command", required=True)

    serve = commands.add_parser("serve", help="run the API server")
    serve.add_argument("--host")
    serve.add_argument("--port", type=int)
    serve.set_defaults(func=cmd_serve)

    config = commands.add_parser("config", help="configuration tools")
    config_sub = config.add_subparsers(dest="config_command", required=True)
    config_sub.add_parser("check", help="validate configuration and exit").set_defaults(
        func=cmd_config_check
    )

    db = commands.add_parser("db", help="database migrations")
    db_sub = db.add_subparsers(dest="db_command", required=True)
    upgrade = db_sub.add_parser("upgrade", help="apply migrations")
    upgrade.add_argument("revision", nargs="?", default="head")
    upgrade.set_defaults(func=cmd_db_upgrade)
    revision = db_sub.add_parser("revision", help="create a migration (contributors)")
    revision.add_argument("-m", "--message", required=True)
    revision.add_argument("--empty", action="store_true", help="skip autogeneration")
    revision.set_defaults(func=cmd_db_revision)

    founder = commands.add_parser("founder", help="founder role management")
    founder_sub = founder.add_subparsers(dest="founder_command", required=True)
    founder_sub.add_parser("show", help="print the current founder").set_defaults(func=cmd_founder)
    assign = founder_sub.add_parser("assign", help="designate the first founder")
    assign.add_argument("handle")
    assign.set_defaults(func=cmd_founder)
    transfer = founder_sub.add_parser("transfer", help="move the founder role to another human")
    transfer.add_argument("handle")
    transfer.set_defaults(func=cmd_founder)

    commands.add_parser("openapi", help="print the OpenAPI schema as JSON").set_defaults(
        func=cmd_openapi
    )

    ledger_cmd = commands.add_parser("ledger", help="ledger tools")
    ledger_sub = ledger_cmd.add_subparsers(dest="ledger_command", required=True)
    ledger_sub.add_parser(
        "reconcile", help="check the ledger against payment records"
    ).set_defaults(func=cmd_ledger_reconcile)

    commands.add_parser(
        "seed-demo", help="create clearly labeled demo accounts and content"
    ).set_defaults(func=cmd_seed_demo)
    return parser


def main(argv: list[str] | None = None) -> None:
    args = build_parser().parse_args(argv)
    args.func(args)


if __name__ == "__main__":
    main()
