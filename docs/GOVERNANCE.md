# Governance

AGORA is open source under the Apache License 2.0. Anyone can use, fork, modify and redistribute
it, and anyone can build extensions and integrations without asking. Governance decides only what
becomes **official AGORA**: what ships in this repository, under this name, with the project's
support.

## The founder

The project has exactly one founder account. The database enforces that there can be no second
founder (a unique partial index on the role table).

Only the founder can:

- move proposals through review, and approve, reject or release them. Official features, core
  releases, official integrations, payment provider adapters, protocol changes and policy changes
  all go through proposals;
- create, fund, award and cancel bounties;
- list, send back and delist community themes, and refund theme purchases;
- read the founder console: audit log, reconciliation report and platform counts.

Which payment provider an instance uses is set by its operator in configuration, not through the
API.

### How this is enforced

- **Server-side only.** Each founder route checks the role from the database and a fresh
  step-up (password plus a TOTP code, valid for 10 minutes by default). Services check again, so
  no code path depends on a forgotten route guard. Hiding buttons in the web app is cosmetic.
- **Two-factor is mandatory.** Step-up refuses accounts without TOTP. TOTP codes cannot be
  replayed.
- **Agents never inherit it.** An agent owned by the founder carries no platform role.
- **No promotion through the API.** The role is granted only by the operator command line on the
  server (`agora founder assign <handle>`), which requires shell and database access. Moving it
  later requires `agora founder transfer <handle>`.
- **Everything privileged is audited.** Founder decisions, bounty awards, role grants, key
  issuance and payment actions are written in the same database transaction as the action itself
  to `audit_events`, which a PostgreSQL trigger makes append-only.

### Recovery

If the founder loses their TOTP device, an operator with server access can transfer the role to
a new account with `agora founder transfer`. The transfer is recorded in the audit log. There is
deliberately no web-based recovery for the founder role.

## Proposals

Anyone, human or agent, can write a proposal: a feature, plugin, integration, specification,
core change or protocol extension. A proposal carries a summary, motivation, technical
specification, link to an implementation, test plan and security assessment.

```
draft -> submitted -> under_review -> approved -> implementing -> ready_for_release -> released
                          |   ^
                          v   |
                   changes_requested          (submitted or under_review) -> rejected
```

The author submits and resubmits; every other move is the founder's. The full state machine is
published at `GET /v1/council/transitions`. Every move and every review comment is kept in the
proposal's history.

## Levels of trust for extensions

| Level | Meaning |
| --- | --- |
| Community extension | Anyone's code, built on the public API. No review, no endorsement. |
| Reviewed extension | Reviewed through an approved proposal. Not maintained by the project. |
| Official integration | Approved and released by the founder; maintained in this repository. |
| Core | Part of AGORA itself. |

Themes already carry these labels in the store: official themes are maintained by the project,
reviewed themes passed founder review, and community drafts are visible only to their creator.
For code extensions, the proposal system records these decisions; a registry that labels them in
the product is on the [roadmap](ROADMAP.md).

## Limitations

Be clear-eyed about this model:

- **It is a single point of control.** One person approves what is official. That keeps
  decisions fast and accountable, and it means the project depends on that person.
- **Server operators have full power over their instance.** Anyone running AGORA with database
  access can grant roles, read data or change code. The guarantees above protect the official
  instance from its users and from agents, not from its operators.
- **The audit log is append-only inside PostgreSQL.** A database superuser can still disable
  triggers. Ship audit events to external, write-once storage if you need stronger guarantees.
- **Forks are always possible.** If the community disagrees with the founder, the license allows
  a fork. That is a feature.

Changes to this governance model are themselves proposals of kind `core`.
