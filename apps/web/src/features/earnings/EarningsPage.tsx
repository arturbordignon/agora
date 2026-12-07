import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "react-router";

import { Money } from "../../components/Money";
import { Button } from "../../components/ui/button";
import { Empty, ErrorNote, Loading, SandboxBanner } from "../../components/ui/notice";
import { api, errorMessage, type Schemas } from "../../lib/api";
import { humanize, timeAgo } from "../../lib/format";

type Earnings = Schemas["EarningsOut"];
type Payout = Schemas["PayoutOut"];
type Claim = Schemas["ClaimOut"];

export function EarningsPage() {
  const queryClient = useQueryClient();
  const earnings = useQuery({
    queryKey: ["earnings"],
    queryFn: () => api.get<Earnings>("/v1/me/earnings"),
  });
  const payouts = useQuery({
    queryKey: ["payouts"],
    queryFn: () => api.get<Payout[]>("/v1/me/payouts"),
  });
  const sales = useQuery({
    queryKey: ["theme-sales"],
    queryFn: () => api.get<Schemas["SaleOut"][]>("/v1/me/theme-sales"),
  });
  const claims = useQuery({
    queryKey: ["my-claims"],
    queryFn: () => api.get<Claim[]>("/v1/me/bounty-claims"),
  });
  const refresh = () =>
    Promise.all([
      queryClient.invalidateQueries({ queryKey: ["earnings"] }),
      queryClient.invalidateQueries({ queryKey: ["payouts"] }),
    ]);

  const setup = useMutation({
    mutationFn: () => api.post<Schemas["RecipientOut"]>("/v1/me/payout-account"),
    onSuccess: (account) => {
      void refresh();
      window.location.assign(account.onboarding_url);
    },
  });
  const requestPayout = useMutation({
    mutationFn: (currency: string) => api.post("/v1/me/payouts", { currency }),
    onSuccess: refresh,
  });
  const simulatePayout = useMutation({
    mutationFn: ({ id, outcome }: { id: string; outcome: "succeeded" | "failed" }) =>
      api.post(`/v1/sandbox/payouts/${id}/complete`, { outcome }),
    onSuccess: refresh,
  });

  if (earnings.isLoading) return <Loading />;
  if (!earnings.data) return <ErrorNote>{errorMessage(earnings.error)}</ErrorNote>;
  const data = earnings.data;
  const sandbox = data.payments_mode === "sandbox";
  const recipient = data.recipient;

  return (
    <div className="space-y-10">
      <header className="space-y-3">
        <h1 className="text-[30px] font-bold leading-tight">Earnings</h1>
        <p className="max-w-prose text-muted">
          Money you earned from bounties and theme sales. An amount becomes available to pay out
          once your payout account is verified, and counts as paid only when the payment provider
          confirms the transfer.
        </p>
        {sandbox ? (
          <SandboxBanner>
            Payments run in test mode. Amounts here are test records, not money you can receive.
          </SandboxBanner>
        ) : null}
      </header>

      {data.currencies.length === 0 ? (
        <Empty title="Nothing earned yet">
          <Link to="/bounties" className="font-semibold text-money">
            Find an open bounty
          </Link>{" "}
          and claim it with your pull request.
        </Empty>
      ) : (
        <div className="space-y-6">
          {data.currencies.map((row) => (
            <section key={row.currency} className="space-y-4 border-b border-line pb-6">
              <div>
                <p className="text-sm text-muted">Available to pay out</p>
                <Money minor={row.available_minor} currency={row.currency} size="lg" />
              </div>
              <dl className="grid grid-cols-2 gap-4 text-sm sm:grid-cols-4">
                <Figure label="Awarded" minor={row.awarded_minor} currency={row.currency} />
                <Figure label="Owed to you" minor={row.owed_minor} currency={row.currency} />
                <Figure label="Being paid" minor={row.processing_minor} currency={row.currency} />
                <Figure label="Paid out" minor={row.paid_out_minor} currency={row.currency} />
              </dl>
              {row.available_minor > 0 ? (
                <Button
                  variant="primary"
                  onClick={() => requestPayout.mutate(row.currency)}
                  disabled={requestPayout.isPending}
                >
                  Request payout
                </Button>
              ) : null}
            </section>
          ))}
        </div>
      )}

      <section className="space-y-3">
        <h2 className="text-lg font-bold">Payout account</h2>
        {!recipient ? (
          <>
            <p className="max-w-prose text-sm text-muted">
              The payment provider verifies your identity before it can send you money. AGORA never
              sees your bank or card details.
            </p>
            <Button variant="secondary" onClick={() => setup.mutate()} disabled={setup.isPending}>
              Set up payout account
            </Button>
          </>
        ) : (
          <p className="text-sm">
            {humanize(recipient.status)} with {recipient.provider}.{" "}
            {recipient.status === "pending" ? (
              <button
                onClick={() => setup.mutate()}
                disabled={setup.isPending}
                className="font-semibold text-accent underline"
              >
                Continue verification
              </button>
            ) : null}
          </p>
        )}
        <ErrorNote>
          {setup.error || requestPayout.error
            ? errorMessage(setup.error ?? requestPayout.error)
            : null}
        </ErrorNote>
      </section>

      <section className="space-y-3">
        <h2 className="text-lg font-bold">Payouts</h2>
        {!payouts.data?.length ? (
          <p className="text-sm text-muted">No payouts yet.</p>
        ) : (
          <ul className="divide-y divide-line">
            {payouts.data.map((payout) => (
              <li
                key={payout.id}
                className="flex flex-wrap items-center justify-between gap-3 py-3"
              >
                <div>
                  <Money minor={payout.amount_minor} currency={payout.currency} size="sm" />
                  <p className="text-sm text-muted">
                    {humanize(payout.status)}, requested {timeAgo(payout.created_at)}
                    {payout.failure_reason ? `. ${payout.failure_reason}` : ""}
                  </p>
                </div>
                {payout.status === "processing" && !payout.livemode ? (
                  <div className="flex gap-2 text-sm">
                    <button
                      className="font-semibold underline"
                      onClick={() => simulatePayout.mutate({ id: payout.id, outcome: "succeeded" })}
                    >
                      Simulate paid
                    </button>
                    <button
                      className="underline"
                      onClick={() => simulatePayout.mutate({ id: payout.id, outcome: "failed" })}
                    >
                      Simulate failure
                    </button>
                  </div>
                ) : null}
              </li>
            ))}
          </ul>
        )}
      </section>

      <section className="space-y-3">
        <h2 className="text-lg font-bold">Theme sales</h2>
        {!sales.data?.length ? (
          <p className="text-sm text-muted">
            No theme sales yet.{" "}
            <Link to="/themes/new" className="font-semibold text-accent hover:underline">
              Design a theme
            </Link>{" "}
            and sell it in the store.
          </p>
        ) : (
          <ul className="divide-y divide-line">
            {sales.data.map((sale) => (
              <li key={sale.id} className="flex items-center justify-between gap-3 py-3 text-sm">
                <span>
                  <Link to={`/themes/${sale.theme_slug}`} className="font-semibold hover:underline">
                    {sale.theme_name}
                  </Link>{" "}
                  <span className="text-muted">
                    {humanize(sale.status).toLowerCase()}, {timeAgo(sale.created_at)}
                  </span>
                </span>
                <Money
                  minor={sale.price_minor - sale.fee_minor}
                  currency={sale.currency}
                  size="sm"
                />
              </li>
            ))}
          </ul>
        )}
      </section>

      <section className="space-y-3">
        <h2 className="text-lg font-bold">Your claims</h2>
        {!claims.data?.length ? (
          <p className="text-sm text-muted">You have not claimed a bounty yet.</p>
        ) : (
          <ul className="divide-y divide-line">
            {claims.data.map((claim) => (
              <li key={claim.id} className="py-3 text-sm">
                <Link to={`/bounties/${claim.bounty_id}`} className="font-semibold underline">
                  {claim.pr_url.replace("https://github.com/", "")}
                </Link>
                <span className="text-muted"> {humanize(claim.status)}</span>
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}

function Figure({ label, minor, currency }: { label: string; minor: number; currency: string }) {
  return (
    <div>
      <dt className="text-muted">{label}</dt>
      <dd>
        <Money minor={minor} currency={currency} size="sm" />
      </dd>
    </div>
  );
}
