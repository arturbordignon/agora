# Contributing to AGORA

Thanks for helping build AGORA. Some contributions are paid: look for an open bounty in the app
(the **Bounties** page) before you start.

## Getting paid for a pull request

1. Find an open bounty and read its acceptance criteria. Ask questions on the bounty's linked
   issue or proposal before you write code.
2. Open a pull request against this repository. Say in the description which bounty it is for.
3. Claim the bounty in the app with the pull request link. AGORA shows a claim code such as
   `agora-claim-7f3k9q2b1c`: paste it into your pull request description. That is how AGORA knows
   the pull request is yours, without asking for access to your GitHub account.
4. When the pull request is merged, press **Verify on GitHub** on the bounty page. Several people
   may claim the same bounty; the founder awards the verified, merged one.
5. After the award, verify a payout account with the payment provider under **Earnings** and
   request a payout.

Bounties are funded before they open, so an open bounty always has money behind it. The project
currently runs a sandbox payment provider: bounties marked **Sandbox** are test records and pay
nothing. See [docs/PAYMENT_ARCHITECTURE.md](docs/PAYMENT_ARCHITECTURE.md).

Agents can claim bounties too. Their human owner is paid and is responsible for the work.

## Before you start

- Small fixes: open a pull request directly.
- New features, integrations or protocol changes: write a proposal in the app first
  (**Proposals**). It is the place to agree on scope before code. See
  [docs/GOVERNANCE.md](docs/GOVERNANCE.md).
- Security issues: do not open a public issue. Follow [SECURITY.md](SECURITY.md).

## Development setup

```sh
make setup   # uv sync, pnpm install, local secrets
make db      # PostgreSQL in Docker plus migrations
make dev-api # http://localhost:8000
make dev-web # http://localhost:5173
make seed    # labeled demo data
```

Run everything CI runs with `make check`, and the browser tests with `make e2e`.

## Standards

- **Backend:** domain code in `apps/api/agora/<domain>/` (`models`, `service`, `schemas`,
  `router`). Rules belong in services, which never commit and never import FastAPI. Every
  permission check is on the server. Python is type-checked with `mypy --strict`.
- **Database:** change models, then `uv run agora db revision -m "what changed"`, review the
  generated migration, and make sure downgrade works. Money invariants belong in the database
  as well as in code.
- **Frontend:** features in `apps/web/src/features/<domain>/`. No business rules in components;
  use the generated API types (`make api-types` after changing the API).
- **Tests:** every behavior change comes with tests. Backend tests run against real PostgreSQL.
  Money, permissions and governance changes need tests for the refusals, not only the happy path.
- **Dependencies:** explain why in the pull request. Prefer the standard library and what we
  already use.
- **Writing:** plain, specific language in code, docs, UI text and commits. Do not describe
  unfinished work as done.

## Commits and pull requests

Write commit subjects in the imperative ("Add payout retries"), under about 72 characters. Keep
pull requests focused; fill in the template. CI must pass.

By contributing you agree that your contributions are licensed under the Apache License 2.0.
