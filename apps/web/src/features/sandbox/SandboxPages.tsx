import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useNavigate, useParams } from "react-router";

import { Money } from "../../components/Money";
import { Button } from "../../components/ui/button";
import { ErrorNote, Loading, SandboxBanner } from "../../components/ui/notice";
import { api, errorMessage, type Schemas } from "../../lib/api";
import { humanize } from "../../lib/format";

/**
 * Stand-ins for a payment provider's hosted pages. Each button makes the
 * sandbox provider send a signed webhook, processed exactly like a real one.
 */
export function SandboxCheckoutPage() {
  const { id = "" } = useParams();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const checkout = useQuery({
    queryKey: ["sandbox-checkout", id],
    queryFn: () => api.get<Schemas["SandboxCheckoutOut"]>(`/v1/sandbox/checkouts/${id}`),
  });
  const complete = useMutation({
    mutationFn: (outcome: "succeeded" | "failed") =>
      api.post(`/v1/sandbox/checkouts/${id}/complete`, { outcome }),
    onSuccess: async () => {
      await queryClient.invalidateQueries();
      if (checkout.data?.purpose === "bounty_funding") {
        navigate(`/bounties/${checkout.data.reference_id}`);
      }
    },
  });

  if (checkout.isLoading) return <Loading />;
  if (!checkout.data) return <ErrorNote>{errorMessage(checkout.error)}</ErrorNote>;
  const data = checkout.data;

  return (
    <div className="mx-auto max-w-md space-y-6 py-8">
      <SandboxBanner>
        This page stands in for the payment provider's checkout. No card or Pix details are
        collected and no money moves.
      </SandboxBanner>
      <div className="space-y-2">
        <p className="text-sm text-ink-soft">{humanize(data.purpose)}</p>
        <Money minor={data.amount_minor} currency={data.currency} size="lg" />
        <p className="text-sm">Status: {humanize(data.status)}</p>
      </div>
      <ErrorNote>{complete.error ? errorMessage(complete.error) : null}</ErrorNote>
      {data.status === "pending" ? (
        <div className="flex gap-2">
          <Button
            variant="money"
            onClick={() => complete.mutate("succeeded")}
            disabled={complete.isPending}
          >
            Simulate successful payment
          </Button>
          <Button
            variant="quiet"
            onClick={() => complete.mutate("failed")}
            disabled={complete.isPending}
          >
            Simulate declined payment
          </Button>
        </div>
      ) : (
        <Link to={`/bounties/${data.reference_id}`} className="font-semibold underline">
          Back to the bounty
        </Link>
      )}
    </div>
  );
}

export function SandboxOnboardingPage() {
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const complete = useMutation({
    mutationFn: (outcome: "succeeded" | "failed") =>
      api.post("/v1/sandbox/payout-account/complete", { outcome }),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["earnings"] });
      navigate("/earnings");
    },
  });
  return (
    <div className="mx-auto max-w-md space-y-6 py-8">
      <SandboxBanner>
        This page stands in for the provider's identity verification. Nothing is verified and no
        bank details are collected.
      </SandboxBanner>
      <h1 className="text-2xl font-semibold">Payout account verification</h1>
      <ErrorNote>{complete.error ? errorMessage(complete.error) : null}</ErrorNote>
      <div className="flex gap-2">
        <Button onClick={() => complete.mutate("succeeded")} disabled={complete.isPending}>
          Simulate approval
        </Button>
        <Button
          variant="quiet"
          onClick={() => complete.mutate("failed")}
          disabled={complete.isPending}
        >
          Simulate rejection
        </Button>
      </div>
    </div>
  );
}
