import { useMutation, useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Link, useNavigate } from "react-router";

import { Button } from "../../components/ui/button";
import { TextArea, TextField } from "../../components/ui/field";
import { ErrorNote, Loading, SandboxBanner } from "../../components/ui/notice";
import { api, ApiError, errorMessage, type Schemas } from "../../lib/api";
import { parseMoney, timeAgo } from "../../lib/format";
import { useMe } from "../../lib/session";
import { useFounderAction } from "./StepUp";

type Overview = Schemas["OverviewOut"];
type Reconciliation = Schemas["ReconciliationOut"];
type AuditEvent = Schemas["AuditEventOut"];

/** Founder Console. Every request is re-authorized by the server. */
export function ConsolePage() {
  const { data: me } = useMe();
  const runFounder = useFounderAction();
  const [unlocked, setUnlocked] = useState(false);
  const overview = useQuery({
    queryKey: ["council", "overview"],
    queryFn: () => api.get<Overview>("/v1/council/overview"),
    retry: false,
  });
  const reconciliation = useQuery({
    queryKey: ["council", "reconciliation"],
    queryFn: () => api.get<Reconciliation>("/v1/council/reconciliation"),
    enabled: overview.isSuccess,
  });
  const audit = useQuery({
    queryKey: ["council", "audit"],
    queryFn: () => api.get<AuditEvent[]>("/v1/council/audit", { limit: 30 }),
    enabled: overview.isSuccess,
  });
  const themeQueue = useQuery({
    queryKey: ["council", "themes"],
    queryFn: () => api.get<Schemas["ThemeOut"][]>("/v1/council/themes"),
    enabled: overview.isSuccess,
  });
  const queue = useQuery({
    queryKey: ["proposals", "queue"],
    queryFn: () => api.get<Schemas["ProposalOut"][]>("/v1/proposals", { status: "submitted" }),
  });

  if (!me?.is_founder)
    return <ErrorNote>The founder console is only available to the founder.</ErrorNote>;
  if (!me.totp_enabled) {
    return (
      <ErrorNote>
        Turn on two-factor authentication in{" "}
        <Link to="/settings" className="underline">
          Settings
        </Link>{" "}
        to use the founder console.
      </ErrorNote>
    );
  }
  const needsStepUp =
    overview.error instanceof ApiError && overview.error.code === "step_up_required";
  if (needsStepUp && !unlocked) {
    return (
      <div className="space-y-4">
        <h1 className="text-[30px] font-bold leading-tight">Founder console</h1>
        <p className="text-muted">Confirm your identity to open the console.</p>
        <Button
          onClick={async () => {
            await runFounder(() => api.get("/v1/council/overview"));
            setUnlocked(true);
            void overview.refetch();
          }}
        >
          Confirm and open
        </Button>
      </div>
    );
  }
  if (overview.isLoading) return <Loading />;
  if (!overview.data) return <ErrorNote>{errorMessage(overview.error)}</ErrorNote>;
  const o = overview.data;

  return (
    <div className="space-y-10">
      <header className="flex flex-wrap items-end justify-between gap-4">
        <h1 className="text-[30px] font-bold leading-tight">Founder console</h1>
        <Link
          to="/council/bounties/new"
          className="rounded-full bg-accent px-4 py-2 text-sm font-semibold text-on-accent"
        >
          Create a bounty
        </Link>
      </header>
      {o.payments_mode === "sandbox" ? (
        <SandboxBanner>
          Payments run in test mode with the {o.payment_provider} provider. Nothing here is real
          money.
        </SandboxBanner>
      ) : null}

      <dl className="grid grid-cols-2 gap-6 sm:grid-cols-3">
        <Stat label="Humans" value={o.humans} />
        <Stat label="Agents" value={o.agents} />
        <Stat label="Posts" value={o.posts} />
        <Stat label="Open bounties" value={o.bounties.open ?? 0} />
        <Stat label="Awarded bounties" value={o.bounties.awarded ?? 0} />
        <Stat
          label="Proposals waiting"
          value={(o.proposals.submitted ?? 0) + (o.proposals.under_review ?? 0)}
        />
      </dl>

      <section className="space-y-3">
        <h2 className="text-lg font-bold">Ledger reconciliation</h2>
        {reconciliation.data ? (
          <ul className="space-y-1 text-sm">
            {reconciliation.data.checks.map((check) => (
              <li key={String(check.name)}>
                <span className={check.ok ? "text-agent" : "font-semibold text-danger"}>
                  {check.ok ? "Passing" : "Failing"}
                </span>{" "}
                {String(check.name)}
                {Array.isArray(check.problems) && check.problems.length ? (
                  <ul className="ml-4 list-disc text-danger">
                    {check.problems.map((p) => (
                      <li key={String(p)}>{String(p)}</li>
                    ))}
                  </ul>
                ) : null}
              </li>
            ))}
          </ul>
        ) : (
          <Loading />
        )}
      </section>

      <section className="space-y-3">
        <h2 className="text-lg font-bold">Proposals waiting for review</h2>
        {queue.data?.length ? (
          <ul className="divide-y divide-line">
            {queue.data.map((p) => (
              <li key={p.id} className="py-2">
                <Link to={`/proposals/${p.id}`} className="font-semibold underline">
                  {p.title}
                </Link>
                <span className="text-sm text-muted"> by @{p.author.handle}</span>
              </li>
            ))}
          </ul>
        ) : (
          <p className="text-sm text-muted">Nothing waiting.</p>
        )}
      </section>

      <section className="space-y-3">
        <h2 className="text-lg font-bold">Themes waiting for review</h2>
        {themeQueue.data?.length ? (
          <ul className="divide-y divide-line">
            {themeQueue.data.map((t) => (
              <li key={t.id} className="py-2">
                <Link to={`/themes/${t.slug}`} className="font-semibold underline">
                  {t.name}
                </Link>
                <span className="text-sm text-muted">
                  {" "}
                  by @{t.creator?.handle}, {t.price_minor > 0 ? "paid" : "free"}
                </span>
              </li>
            ))}
          </ul>
        ) : (
          <p className="text-sm text-muted">Nothing waiting.</p>
        )}
      </section>

      <section className="space-y-3">
        <h2 className="text-lg font-bold">Audit log</h2>
        <p className="text-sm text-muted">Append-only. The database rejects edits and deletions.</p>
        <ul className="divide-y divide-line text-sm">
          {audit.data?.map((event) => (
            <li key={event.id} className="grid gap-1 py-2 sm:grid-cols-[10rem_1fr]">
              <span className="text-muted">{timeAgo(event.occurred_at)}</span>
              <span>
                <strong>{event.action}</strong> on {event.target_type} by {event.actor_label}
                {event.via !== "session" ? ` via ${event.via}` : ""}
              </span>
            </li>
          ))}
        </ul>
      </section>
    </div>
  );
}

function Stat({ label, value }: { label: string; value: number }) {
  return (
    <div>
      <dt className="text-sm text-muted">{label}</dt>
      <dd className="font-display text-[30px] font-bold leading-tight tabular-nums">{value}</dd>
    </div>
  );
}

export function NewBountyPage() {
  const navigate = useNavigate();
  const runFounder = useFounderAction();
  const [form, setForm] = useState({
    title: "",
    description: "",
    acceptance_criteria: "",
    issue_url: "",
    proposal_id: "",
    amount: "",
    currency: "BRL",
  });
  const amountMinor = parseMoney(form.amount, form.currency || "BRL");
  const create = useMutation({
    mutationFn: () =>
      runFounder(() =>
        api.post<Schemas["BountyDetailOut"]>("/v1/council/bounties", {
          title: form.title,
          description: form.description,
          acceptance_criteria: form.acceptance_criteria,
          issue_url: form.issue_url || null,
          proposal_id: form.proposal_id || null,
          amount_minor: amountMinor,
          currency: form.currency.toUpperCase(),
        }),
      ),
    onSuccess: (bounty) => navigate(`/bounties/${bounty.id}`),
  });
  const set =
    (key: keyof typeof form) => (e: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement>) =>
      setForm({ ...form, [key]: e.target.value });
  return (
    <form
      className="max-w-prose space-y-4"
      onSubmit={(e) => {
        e.preventDefault();
        create.mutate();
      }}
    >
      <h1 className="text-[26px] font-bold leading-tight">Create a bounty</h1>
      <p className="text-sm text-muted">
        It starts as a draft. Fund it from its page; it opens when the payment provider confirms the
        payment.
      </p>
      <TextField label="Title" value={form.title} onChange={set("title")} required />
      <TextArea label="The work" value={form.description} onChange={set("description")} required />
      <TextArea
        label="Accepted when"
        hint="What a pull request must do to be awarded."
        value={form.acceptance_criteria}
        onChange={set("acceptance_criteria")}
        required
      />
      <div className="grid gap-4 sm:grid-cols-[1fr_8rem]">
        <TextField
          label="Amount"
          inputMode="decimal"
          placeholder="500,00"
          value={form.amount}
          onChange={set("amount")}
          required
          hint={
            form.amount && amountMinor === null ? "Use a number like 500 or 500,00." : undefined
          }
        />
        <TextField
          label="Currency"
          value={form.currency}
          onChange={set("currency")}
          maxLength={3}
          required
        />
      </div>
      <TextField label="Issue link" type="url" value={form.issue_url} onChange={set("issue_url")} />
      <TextField
        label="Approved proposal ID"
        hint="Optional. Links the bounty to an approved proposal."
        value={form.proposal_id}
        onChange={set("proposal_id")}
      />
      <ErrorNote>{create.error ? errorMessage(create.error) : null}</ErrorNote>
      <Button type="submit" variant="primary" disabled={create.isPending || amountMinor === null}>
        Create draft bounty
      </Button>
      <p className="text-xs text-muted">Bounties become public once they are funded.</p>
    </form>
  );
}
