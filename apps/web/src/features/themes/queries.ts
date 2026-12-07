import { useQuery } from "@tanstack/react-query";

import { api, type Schemas } from "../../lib/api";
import type { ThemeTokens } from "../../lib/theme";

export type Theme = Omit<Schemas["ThemeOut"], "tokens"> & { tokens: ThemeTokens };
export type LibraryItem = { theme: Theme; source: Schemas["LibraryItemOut"]["source"] };

export interface ThemeSchema {
  colors: Record<string, string>;
  fonts: Record<string, string>;
  radii: string[];
  densities: string[];
  contrast: Array<{ foreground: string; background: string; minimum: number }>;
}

export function useThemes(price?: "free" | "paid") {
  return useQuery({
    queryKey: ["themes", price ?? "all"],
    queryFn: () => api.get<Theme[]>("/v1/themes", { price }),
  });
}

export function useThemeDetail(slug: string) {
  return useQuery({
    queryKey: ["themes", "detail", slug],
    queryFn: () => api.get<Theme>(`/v1/themes/${slug}`),
  });
}

export function useThemeSchema() {
  return useQuery({
    queryKey: ["themes", "schema"],
    queryFn: () => api.get<ThemeSchema>("/v1/themes/schema"),
    staleTime: Infinity,
  });
}
