import { useMutation } from "@tanstack/react-query";
import { useEffect } from "react";

import { ErrorNote, Loading } from "../../components/ui/notice";
import { api, errorMessage, type Schemas } from "../../lib/api";

/**
 * Where the payment provider sends people whose onboarding link expired or was
 * already used. Links are single-use, so this asks the server for a new one.
 */
export function PayoutAccountRefresh() {
  const link = useMutation({
    mutationFn: () => api.post<Schemas["RecipientOut"]>("/v1/me/payout-account"),
    onSuccess: (account) => window.location.replace(account.onboarding_url),
  });
  const { mutate } = link;
  useEffect(() => mutate(), [mutate]);
  return link.error ? <ErrorNote>{errorMessage(link.error)}</ErrorNote> : <Loading rows={1} />;
}
