# Running payments on Stripe

AGORA uses Stripe Checkout to take payments (bounty funding, theme purchases) and Stripe Connect
to pay contributors and theme creators. Start in test mode: test keys never move real money and
AGORA labels everything they create as test mode.

## What you need to know first

- **Brazil is domestic only.** Stripe restricts cross-border flows for accounts in Brazil, and
  transfers require the platform and the connected account to be in the same region. An AGORA
  instance run from a Brazilian Stripe account can pay only people with Brazilian bank accounts.
- **Pix is invite-only for businesses in Brazil.** Cards work at once. Ask Stripe to enable Pix,
  then add `"pix"` to `payments.stripe.payment_method_types`. Pix is confirmed asynchronously;
  AGORA waits for Stripe's confirmation before opening a bounty or granting a theme.
- **Fees are the platform's.** Stripe's processing fee is recorded in the ledger as an expense
  (`provider_fees:<CUR>`). Contributors and creators receive their full share.
- **Real money needs advice first.** See the last section of
  [PAYMENT_ARCHITECTURE.md](PAYMENT_ARCHITECTURE.md).

## 1. Stripe account

1. Create a Stripe account and stay in **test mode**.
2. Turn on **Connect** for the account. AGORA creates connected accounts with Stripe-hosted
   onboarding and the Express dashboard, with the platform paying fees and covering losses.

## 2. Keys and secrets

Secrets are files, never part of `agora.toml`. For the Docker stack put them in
`deployments/docker/secrets/` (git-ignored) and add them to `docker-compose.yaml`'s `secrets:`
list for the `api` service; on other platforms use your secret manager.

| Secret | Value |
| --- | --- |
| `stripe_secret_key` | Your secret key: `sk_test_...` in test mode, `sk_live_...` in production |
| `stripe_webhook_secret` | Signing secret of the account webhook endpoint (`whsec_...`) |
| `stripe_connect_webhook_secret` | Signing secret of the Connect webhook endpoint (`whsec_...`) |

AGORA refuses to start with a live key while `payments.mode = "sandbox"`, or a test key in
`production`, and refuses live payments on a database that holds test-mode records.

## 3. Configuration

```toml
[payments]
mode = "sandbox"          # "production" only with live keys and legal review done
provider = "stripe"
default_currency = "BRL"

[payments.stripe]
api_version = "2026-10-28.endive"
payment_method_types = ["card"]   # add "pix" once Stripe enables it
```

`server.web_origin` must be the public address of the web app: Stripe returns payers there after
Checkout and returns people there after onboarding.

## 4. Webhooks

Create two endpoints in the Stripe Dashboard, both pointing at
`https://<your api>/v1/webhooks/stripe`:

1. **Account endpoint**, events: `checkout.session.completed`,
   `checkout.session.async_payment_succeeded`, `checkout.session.async_payment_failed`,
   `checkout.session.expired`, `refund.created`, `refund.updated`, `refund.failed`.
2. **Connect endpoint** ("listen to events on connected accounts"), event: `account.updated`.

Put each endpoint's signing secret in the matching secret file. AGORA verifies every event's
signature, rejects events older than five minutes, stores each event id once, and acknowledges
events about objects it did not create.

For local development, the Stripe CLI can forward both kinds of events:

```sh
stripe listen \
  --forward-to localhost:8000/v1/webhooks/stripe \
  --forward-connect-to localhost:8000/v1/webhooks/stripe
```

It prints one signing secret; use it for both secret files.

## 5. Try the whole flow in test mode

1. As founder, create and fund a bounty. Stripe Checkout opens; pay with a
   [Stripe test card](https://docs.stripe.com/testing).
2. Back on AGORA the bounty page waits for Stripe's confirmation, then opens the bounty.
3. As a contributor, claim it, add the claim code to the pull request, verify the merge, and have
   the founder award it.
4. Under **Earnings**, set up the payout account. Stripe's test onboarding accepts test data.
5. Request the payout. AGORA creates one Stripe transfer per earning, each naming the charge that
   funded it (`source_transaction`, which Stripe requires for Brazil). Stripe completes the
   transfer when that charge's funds are available.
6. Run `agora ledger reconcile`; every check should pass.

## What AGORA does not handle yet

- Transfer reversals made in the Stripe Dashboard are not reflected in AGORA.
- Disputes (chargebacks) are not imported; handle them in the Stripe Dashboard.
- Payouts from a connected account to a bank are Stripe's; AGORA's responsibility ends at the
  transfer.
