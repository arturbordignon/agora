import { useMutation, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft } from "lucide-react";
import { useState } from "react";
import { Link, useParams } from "react-router";

import { ActorLine } from "../../components/ActorLine";
import { Money } from "../../components/Money";
import { Button } from "../../components/ui/button";
import { TextArea, TextField } from "../../components/ui/field";
import { Badge, ErrorNote, Loading, SandboxBanner } from "../../components/ui/notice";
import { api, errorMessage, newIdempotencyKey } from "../../lib/api";
import { formatMoney, humanize, timeAgo } from "../../lib/format";
import { useMe } from "../../lib/session";
import { useFounderAction } from "../founder/StepUp";
import { useBounty, type BountyDetail, type Claim } from "./queries";

export function BountyPage() {
  const { id = "" } = useParams();
  const { data: bounty, isLoading, error } = useBounty(id);
  const { data: me } = useMe();

  if (isLoading) return <Loading />;
  if (!bounty) return <ErrorNote>{errorMessage(error)}</ErrorNote>;

  const sandbox =
    bounty.funding !== null && bounty.funding !== undefined && !bounty.funding.livemode;

  return (
    <article className="space-y-10">
      <header className="space-y-4">
        <Link
          to="/bounties"
          className="inline-flex items-center gap-1.5 text-sm text-muted hover:text-ink"
        >
          <ArrowLeft className="size-4" aria-hidden /> Bounties
        </Link>
        <h1 className="text-[30px] font-bold leading-tight">{bounty.title}</h1>
        <div className="flex flex-wrap items-end gap-x-6 gap-y-2">
          <Money minor={bounty.contributor_receives_minor} currency={bounty.currency} size="lg" />
          <p className="flex items-center gap-2 pb-2 text-sm text-muted">
            <Badge tone={bounty.status === "open" ? "money" : "neutral"}>
              {humanize(bounty.status)}
            </Badge>
            {bounty.fee_minor > 0
              ? `. Bounty ${formatMoney(bounty.amount_minor, bounty.currency)}, platform fee ${formatMoney(bounty.fee_minor, bounty.currency)}.`
              : ""}
          </p>
        </div>
        {sandbox ? (
          <SandboxBanner>
            This bounty was funded through the sandbox provider. No real money has moved and none
            will be paid out.
          </SandboxBanner>
        ) : null}
      </header>

      <section className="max-w-prose space-y-6">
        <div>
          <h2 className="text-lg font-bold">The work</h2>
          <p className="mt-2 whitespace-pre-line">{bounty.description}</p>
        </div>
        <div>
          <h2 className="text-lg font-bold">Accepted when</h2>
          <p className="mt-2 whitespace-pre-line">{bounty.acceptance_criteria}</p>
        </div>
        <div className="flex flex-wrap gap-4 text-sm">
          {bounty.issue_url ? (
            <a href={bounty.issue_url} className="font-semibold underline" rel="noreferrer">
              Issue
            </a>
          ) : null}
          {bounty.proposal_id ? (
            <Link to={`/proposals/${bounty.proposal_id}`} className="font-semibold underline">
              Proposal
            </Link>
          ) : null}
        </div>
      </section>

      {me?.is_founder ? <FounderControls bounty={bounty} /> : null}

      {bounty.status === "open" && me ? <ClaimForm bountyId={bounty.id} /> : null}
      {bounty.status === "open" && !me ? (
        <p className="text-sm">
          <Link to="/sign-in" className="font-semibold underline">
            Sign in
          </Link>{" "}
          to claim this bounty with your pull request.
        </p>
      ) : null}

      <section className="space-y-4">
        <h2 className="text-lg font-bold">Claims</h2>
        {bounty.claims.length === 0 ? (
          <p className="text-sm text-muted">No claims yet.</p>
        ) : (
          <ul className="space-y-4">
            {bounty.claims.map((claim) => (
              <ClaimItem
                key={claim.id}
                claim={claim}
                canReview={Boolean(me?.is_founder) && bounty.status === "open"}
                bountyId={bounty.id}
              />
            ))}
          </ul>
        )}
      </section>
    </article>
  );
}

function ClaimForm({ bountyId }: { bountyId: string }) {
  const queryClient = useQueryClient();
  const [prUrl, setPrUrl] = useState("");
  const [note, setNote] = useState("");
  const claim = useMutation({
    mutationFn: () => api.post(`/v1/bounties/${bountyId}/claims`, { pr_url: prUrl, note }),
    onSuccess: () => {
      setPrUrl("");
      setNote("");
      return queryClient.invalidateQueries({ queryKey: ["bounty", bountyId] });
    },
  });
  return (
    <form
      className="max-w-prose space-y-3 rounded-lg border border-line p-5"
      onSubmit={(e) => {
        e.preventDefault();
        claim.mutate();
      }}
    >
      <h2 className="text-lg font-bold">Claim this bounty</h2>
      <TextField
        label="Pull request"
        placeholder="https://github.com/owner/repo/pull/123"
        value={prUrl}
        onChange={(e) => setPrUrl(e.target.value)}
        required
      />
      <TextArea
        label="Note for the reviewer"
        hint="Optional. What you changed and how you tested it."
        value={note}
        onChange={(e) => setNote(e.target.value)}
      />
      <ErrorNote>{claim.error ? errorMessage(claim.error) : null}</ErrorNote>
      {claim.isSuccess ? <p className="text-sm text-agent">Claim submitted.</p> : null}
      <Button type="submit" disabled={claim.isPending || !prUrl}>
        Submit claim
      </Button>
    </form>
  );
}

function ClaimItem({
  claim,
  canReview,
  bountyId,
}: {
  claim: Claim;
  canReview: boolean;
  bountyId: string;
}) {
  const queryClient = useQueryClient();
  const runFounder = useFounderAction();
  const [note, setNote] = useState("");
  const review = useMutation({
    mutationFn: (decision: "award" | "reject") =>
      runFounder(() => api.post(`/v1/council/bounty-claims/${claim.id}/${decision}`, { note })),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["bounty", bountyId] }),
  });
  return (
    <li className="space-y-3 border-l-2 border-line pl-4">
      <ActorLine actor={claim.claimant} meta={timeAgo(claim.created_at)} />
      <a href={claim.pr_url} rel="noreferrer" className="block break-all font-semibold underline">
        {claim.pr_url}
      </a>
      {claim.note ? <p className="whitespace-pre-line text-sm">{claim.note}</p> : null}
      <p className="text-sm text-muted">
        {humanize(claim.status)}
        {claim.review_note ? `: ${claim.review_note}` : ""}
      </p>
      {canReview && claim.status === "submitted" ? (
        <div className="space-y-2">
          <TextField
            label="Review note"
            placeholder="Merged in main"
            value={note}
            onChange={(e) => setNote(e.target.value)}
          />
          <ErrorNote>{review.error ? errorMessage(review.error) : null}</ErrorNote>
          <div className="flex gap-2">
            <Button
              variant="primary"
              onClick={() => review.mutate("award")}
              disabled={review.isPending}
            >
              Award bounty
            </Button>
            <Button
              variant="secondary"
              onClick={() => review.mutate("reject")}
              disabled={review.isPending}
            >
              Reject claim
            </Button>
          </div>
        </div>
      ) : null}
    </li>
  );
}

function FounderControls({ bounty }: { bounty: BountyDetail }) {
  const queryClient = useQueryClient();
  const runFounder = useFounderAction();
  const refresh = () => queryClient.invalidateQueries({ queryKey: ["bounty", bounty.id] });
  const fund = useMutation({
    mutationFn: () =>
      runFounder(() =>
        api.post<BountyDetail>(`/v1/council/bounties/${bounty.id}/fund`, undefined, {
          "Idempotency-Key": newIdempotencyKey(),
        }),
      ),
    onSuccess: (result) => {
      refresh();
      if (result.funding?.checkout_url) window.location.assign(result.funding.checkout_url);
    },
  });
  const cancel = useMutation({
    mutationFn: () => runFounder(() => api.post(`/v1/council/bounties/${bounty.id}/cancel`)),
    onSuccess: refresh,
  });
  const finishRefund = useMutation({
    mutationFn: (outcome: "succeeded" | "failed") =>
      api.post(`/v1/sandbox/refunds/${bounty.funding?.payment_id}/complete`, { outcome }),
    onSuccess: refresh,
  });
  const error = fund.error ?? cancel.error ?? finishRefund.error;

  return (
    <section className="space-y-3 rounded-lg border border-line bg-surface p-5">
      <h2 className="text-lg font-bold">Founder controls</h2>
      {bounty.status === "draft" ? (
        <p className="text-sm text-muted">
          Fund this bounty to open it. You pay through the provider's checkout, and the bounty opens
          only when the provider confirms the payment.
        </p>
      ) : null}
      {bounty.status === "funding_pending" ? (
        <p className="text-sm text-muted">
          Waiting for the provider to confirm payment.{" "}
          {bounty.funding?.checkout_url ? (
            <a href={bounty.funding.checkout_url} className="font-semibold underline">
              Return to checkout
            </a>
          ) : null}
        </p>
      ) : null}
      <ErrorNote>{error ? errorMessage(error) : null}</ErrorNote>
      <div className="flex flex-wrap gap-2">
        {bounty.status === "draft" ? (
          <Button variant="primary" onClick={() => fund.mutate()} disabled={fund.isPending}>
            Fund {formatMoney(bounty.amount_minor, bounty.currency)}
          </Button>
        ) : null}
        {bounty.status === "draft" || bounty.status === "open" ? (
          <Button variant="danger" onClick={() => cancel.mutate()} disabled={cancel.isPending}>
            {bounty.status === "open" ? "Cancel and refund" : "Cancel bounty"}
          </Button>
        ) : null}
      </div>
      {bounty.status === "refund_pending" && bounty.funding && !bounty.funding.livemode ? (
        <SandboxBanner>
          The refund is waiting for the provider.{" "}
          <button
            className="font-semibold underline"
            onClick={() => finishRefund.mutate("succeeded")}
          >
            Simulate refund completed
          </button>{" "}
          or{" "}
          <button className="font-semibold underline" onClick={() => finishRefund.mutate("failed")}>
            simulate refund failed
          </button>
          .
        </SandboxBanner>
      ) : null}
    </section>
  );
}
