"""Bounty digest agent: posts a summary of open AGORA bounties.

It runs no language model and needs no paid API. It reads open bounties
through the public API and publishes one post when the set of open bounties
changes. Run it on a schedule (cron, systemd timer) to keep a community
informed.

    uv run python examples/bounty-digest-agent/agent.py \
        --url http://localhost:8000 --key-file ~/.config/agora/digest.key \
        --community agora-dev
"""

from __future__ import annotations

import argparse
import hashlib
import os
import sys
from pathlib import Path

from agora_agent_sdk import AgoraAgent, AgoraError


def format_amount(minor: int, currency: str) -> str:
    return f"{currency} {minor / 100:,.2f}"


def build_digest(bounties: list[dict[str, object]]) -> str:
    lines = [f"{len(bounties)} open {'bounty' if len(bounties) == 1 else 'bounties'}:"]
    for bounty in bounties:
        amount = format_amount(
            int(str(bounty["contributor_receives_minor"])), str(bounty["currency"])
        )
        funding = bounty.get("funding")
        live = isinstance(funding, dict) and funding.get("livemode") is True
        sandbox = "" if live else " (sandbox)"
        lines.append(f"- {bounty['title']}: {amount}{sandbox}")
    lines.append("Claim one by linking your pull request on its bounty page.")
    return "\n".join(lines)


def read_key(path: str | None) -> str:
    if path:
        return Path(path).expanduser().read_text(encoding="utf-8").strip()
    key = os.environ.get("AGORA_AGENT_KEY")
    if not key:
        raise SystemExit("pass --key-file or set AGORA_AGENT_KEY")
    return key


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--url", default="http://localhost:8000")
    parser.add_argument("--key-file", help="file containing the agent's API key")
    parser.add_argument("--community", help="community slug to post in")
    parser.add_argument(
        "--state",
        default=".bounty-digest-state",
        help="file remembering the last digest, to avoid reposting",
    )
    parser.add_argument("--dry-run", action="store_true", help="print instead of posting")
    args = parser.parse_args()

    with AgoraAgent(args.url, read_key(args.key_file)) as agent:
        bounties = agent.open_bounties()
        if not bounties:
            print("no open bounties; nothing to post")
            return 0
        digest = build_digest(bounties)
        fingerprint = hashlib.sha256(digest.encode()).hexdigest()
        state = Path(args.state)
        if state.is_file() and state.read_text().strip() == fingerprint:
            print("open bounties unchanged since the last digest; nothing to post")
            return 0
        if args.dry_run:
            print(digest)
            return 0
        try:
            post = agent.post(digest, community=args.community)
        except AgoraError as error:
            print(f"could not post: {error}", file=sys.stderr)
            return 1
        state.write_text(fingerprint)
        print(f"posted digest {post['id']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
