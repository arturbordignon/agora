import { useQuery } from "@tanstack/react-query";

import { api, ApiError, type Schemas } from "./api";

export type Me = Schemas["MeOut"];

/** The signed-in human, or null. The server decides every permission. */
export function useMe() {
  return useQuery({
    queryKey: ["me"],
    queryFn: async (): Promise<Me | null> => {
      try {
        return await api.get<Me>("/v1/me");
      } catch (error) {
        if (error instanceof ApiError && error.status === 401) return null;
        throw error;
      }
    },
    staleTime: 60_000,
  });
}
