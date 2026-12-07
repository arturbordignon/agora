import { useQueryClient } from "@tanstack/react-query";
import { CircleCheck, Loader } from "lucide-react";
import { useEffect } from "react";
import { useSearchParams } from "react-router";

/**
 * Shown after the payment provider's checkout sends the payer back. The page
 * never trusts the redirect: it waits for the provider's confirmation (a
 * verified webhook on the server) and refreshes until it arrives.
 */
export function CheckoutReturn({ pending }: { pending: boolean }) {
  const [params] = useSearchParams();
  const queryClient = useQueryClient();
  const outcome = params.get("checkout");

  useEffect(() => {
    if (outcome !== "success" || !pending) return;
    const id = setInterval(() => void queryClient.invalidateQueries(), 2500);
    return () => clearInterval(id);
  }, [outcome, pending, queryClient]);

  if (outcome === "cancelled") {
    return (
      <p className="rounded-md border border-line bg-surface px-4 py-3 text-sm">
        Checkout cancelled. Nothing was charged.
      </p>
    );
  }
  if (outcome !== "success") return null;
  return pending ? (
    <p
      role="status"
      className="flex items-center gap-2 rounded-md border border-line bg-surface px-4 py-3 text-sm"
    >
      <Loader className="size-4 animate-spin text-accent" aria-hidden />
      Waiting for the payment provider to confirm your payment. Pix can take a minute; this page
      updates on its own.
    </p>
  ) : (
    <p
      role="status"
      className="flex items-center gap-2 rounded-md border border-line bg-surface px-4 py-3 text-sm"
    >
      <CircleCheck className="size-4 text-agent" aria-hidden />
      Payment confirmed.
    </p>
  );
}
