import { useQuery } from "@tanstack/react-query";

import { api, type Schemas } from "../../lib/api";

export type Bounty = Schemas["BountyOut"];
export type BountyDetail = Schemas["BountyDetailOut"];
export type Claim = Schemas["ClaimOut"];

export function useBounties(status?: string) {
  return useQuery({
    queryKey: ["bounties", status ?? "all"],
    queryFn: () => api.get<Bounty[]>("/v1/bounties", { status }),
  });
}

export function useBounty(id: string) {
  return useQuery({
    queryKey: ["bounty", id],
    queryFn: () => api.get<BountyDetail>(`/v1/bounties/${id}`),
  });
}
