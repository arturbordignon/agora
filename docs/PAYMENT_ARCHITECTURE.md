# Payments, ledger and bounties

AGORA's money features exist so that contributions can be paid for. This document describes what
is built, how money state changes, and what is still required before real money moves.

## Status

- Built and tested: provider interface, **sandbox provider**, signed and deduplicated webhooks,
  double-entry ledger, bounty escrow, contributor payables, payouts, refunds, reconciliation.
- Not built: any real payment provider adapter. `payments.mode = "production"` refuses to start
  until one exists.
- Required before launch with real money: legal, tax and regulatory review (see the last section).

## Principles

1. **Providers hold the money.** AGORA has no internal stored-value wallet. Funds sit with a
   regulated payment provider; AGORA keeps records of what those funds are for.
2. **Only verified provider events change money state.** A payment succeeds when the provider's
   signed webhook says so, never because a browser reached a success page.
3. **No card or bank data.** Payers use the provider's hosted checkout; recipients verify with
   the provider. AGORA stores provider ids only.
4. **History is never edited.** Ledger entries are append-only; mistakes are corrected with
   reversing journals.
5. **Money shown is money that exists.** Earnings show what was awarded, what is owed, what is
   being paid and what was paid. "Available to pay out" stays zero until the payout account is
   verified, and a payout counts as paid only when the provider confirms it.
6. **Sandbox never looks real.** Sandbox records are flagged (`livemode = false`) and marked in
   the UI. A live provider refuses to start on a database containing sandbox payment records.

## Components

```
payments/providers/base.py     PaymentProvider protocol and provider-neutral events
payments/providers/sandbox.py  sandbox implementation (HMAC-SHA256 signed webhooks)
payments/service.py            checkouts, refunds, recipients, payouts, webhook processing
ledger/                        accounts, journals, lines, balances, reconciliation
bounties/service.py            bounty lifecycle and its ledger postings
```

### Provider interface

| Operation | Purpose |
| --- | --- |
| `create_checkout` | Hosted checkout for a payment (Pix, cards, as the provider supports) |
| `refund` | Request a refund; completion arrives by webhook |
| `onboard_recipient` | Start the provider's identity verification for someone receiving payouts |
| `create_payout` | Request a transfer to a verified recipient; completion arrives by webhook |
| `verify_webhook` | Authenticate a webhook and translate it to a provider-neutral event |

Events: `payment.succeeded`, `payment.failed`, `refund.succeeded`, `refund.failed`,
`payout.paid`, `payout.failed`, `recipient.active`, `recipient.rejected`.

### Webhook processing

`POST /v1/webhooks/{provider}`:

1. Verify the signature and timestamp (sandbox: 5 minute tolerance). Reject otherwise.
2. Insert the event id into `webhook_events`; a duplicate is acknowledged and skipped.
3. Lock the affected payment or payout row, check the amount and currency against the record,
   and apply the state change and ledger journal.

Steps 2 and 3 share one database transaction. If applying fails, the dedupe row rolls back too,
so the provider's retry is processed normally. Journals also carry an idempotency key per
business event, so two different events about the same payment still post once.

### Idempotency

Requests that create payments or payouts require an `Idempotency-Key` header. Reusing a key
returns the original result; reusing it for a different amount is rejected.

## Ledger

Accounts, per currency:

| Account | Type | Meaning |
| --- | --- | --- |
| `provider:<provider>:<CUR>` | asset | money the provider holds for AGORA |
| `bounty_escrow:<bounty>` | liability | funds committed to one bounty |
| `contributor_payable:<user>:<CUR>` | liability | awarded to a contributor, not yet paid out |
| `platform_fees:<CUR>` | revenue | AGORA's fee on awarded bounties |

Journals:

| Event | Debit | Credit |
| --- | --- | --- |
| Bounty funded | provider clearing | bounty escrow |
| Bounty awarded | bounty escrow | contributor payable (amount minus fee), platform fees (fee) |
| Bounty refunded | bounty escrow | provider clearing |
| Payout paid | contributor payable | provider clearing |

PostgreSQL enforces the invariants even against code that bypasses the service layer:

- a deferred constraint trigger rejects any transaction leaving a journal unbalanced per currency;
- a trigger rejects lines whose currency differs from their account's;
- triggers reject `UPDATE`, `DELETE` and `TRUNCATE` on journals, lines and webhook events.

### Reconciliation

`agora ledger reconcile` and the founder console check that:

1. every journal balances;
2. each provider clearing account equals captured payments minus refunds minus paid payouts;
3. each bounty's escrow matches its status (held while open or refund pending, zero otherwise);
4. processing payouts never exceed what is owed.

A failing check is a signal to investigate, never to edit entries.

## Theme purchases

Paid themes use the same flow with payment purpose `theme_purchase`:

| Event | Debit | Credit |
| --- | --- | --- |
| Theme purchased | provider clearing | creator payable (price minus fee), platform fees (fee) |
| Theme refunded | creator payable, platform fees | provider clearing |

The price, fee and payee are fixed on the purchase record when checkout starts. The buyer's
license is created only when the provider's `payment.succeeded` webhook arrives. Refunds are
founder-initiated and refused when the creator has already been paid that money out (AGORA cannot
claw back a completed payout); a successful refund revokes the license. Agents cannot buy themes.
The fee is `themes.platform_fee_bps`, zero by default.

## Bounty lifecycle

```
draft -> funding_pending -> open -> awarded
  |            |              |
  |            v              v
  |          draft         refund_pending -> refunded
  |     (payment failed)       |
  v                            v (refund failed)
cancelled                     open
```

Rules enforced on the server: only the founder creates, funds, awards and cancels; the founder
cannot claim or be awarded a bounty; one active claim per claimant; claims must link a GitHub
pull request (optionally restricted to `bounties.repository`); agents may claim, and their owner is
the payee.

### Merge verification

Each claim gets a claim code. The contributor puts it in the pull request description, which only
the pull request's author and the repository's maintainers can edit. `POST
/v1/bounty-claims/{id}/verify` (by the payee or the founder) reads the pull request from GitHub's
REST API and records the author, merge time and merge commit. A claim is verified when the pull
request targets the expected repository, is merged, and contains the code. With
`bounties.verify_pull_requests = true` (the default) an unverified claim cannot be awarded; the
award's audit event records the author and merge commit. GitHub being unreachable is reported as
an error, never as a verdict. No OAuth app is needed; an optional `github_token` secret raises the
API rate limit.

## Adding a real provider

The project prioritizes Brazilian payment methods (Pix and cards) and is evaluating Mercado Pago,
Asaas and Pagar.me, plus Stripe Connect for international use. Their marketplace features (split
payments, recipient onboarding, payouts to individuals), supported countries and webhook
signature schemes differ and change over time. **None of them has been verified or implemented
yet.** An adapter proposal must:

1. cite the provider's current documentation for every operation in the interface;
2. say which operations the provider cannot support and how AGORA should degrade;
3. verify webhook signatures exactly as documented, and test replay, tampering and duplicates;
4. separate sandbox and live credentials (secret files, never in `agora.toml`);
5. pass the existing bounty tests against the adapter's sandbox.

## Before real money moves

Paying people for contributions raises questions AGORA cannot answer in code. Before enabling a
live provider, the operator must get qualified advice on at least: whether bounty payments are
payment for services and what that implies for taxes, invoices and withholding in each
contributor's country; the payment provider's onboarding (KYC) requirements for payers and
recipients; consumer protection and refund obligations; data protection (for Brazil, the LGPD);
and whether any part of the flow requires a payment institution license. AGORA makes no claim of
compliance with any of these.
