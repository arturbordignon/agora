import { useQuery, useQueryClient } from "@tanstack/react-query";
import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from "react";

import { api } from "../../lib/api";
import { useMe } from "../../lib/session";
import {
  applyTokens,
  cacheTheme,
  cachedTheme,
  currentMode,
  setMode as storeMode,
  type ActiveTheme,
  type Mode,
} from "../../lib/theme";

interface ThemeContextValue {
  theme: ActiveTheme | null;
  previewing: ActiveTheme | null;
  mode: Mode;
  setMode: (mode: Mode) => void;
  preview: (theme: ActiveTheme) => void;
  endPreview: () => void;
  activate: (slug: string | null) => Promise<void>;
}

const ThemeContext = createContext<ThemeContextValue | null>(null);

export function ThemeProvider({ children }: { children: ReactNode }) {
  const queryClient = useQueryClient();
  const { data: me } = useMe();
  const [mode, setModeState] = useState<Mode>(currentMode);
  const [previewing, setPreviewing] = useState<ActiveTheme | null>(null);
  const active = useQuery({
    queryKey: ["theme", me?.actor.id ?? "anonymous"],
    queryFn: () => api.get<ActiveTheme>("/v1/theme"),
    initialData: cachedTheme() ?? undefined,
    staleTime: 60_000,
  });
  const theme = active.data ?? null;
  const shown = previewing ?? theme;

  useEffect(() => {
    if (theme && !previewing) cacheTheme(theme);
  }, [theme, previewing]);

  useEffect(() => {
    if (shown) applyTokens(shown.tokens, mode);
  }, [shown, mode]);

  useEffect(() => {
    if (mode !== "system") return;
    const query = matchMedia("(prefers-color-scheme: dark)");
    const onChange = () => shown && applyTokens(shown.tokens, mode);
    query.addEventListener("change", onChange);
    return () => query.removeEventListener("change", onChange);
  }, [mode, shown]);

  const setMode = useCallback((next: Mode) => {
    storeMode(next);
    setModeState(next);
  }, []);

  const activate = useCallback(
    async (slug: string | null) => {
      const result = await api.put<ActiveTheme>("/v1/me/theme", { slug });
      setPreviewing(null);
      queryClient.setQueryData(["theme", me?.actor.id ?? "anonymous"], result);
      await queryClient.invalidateQueries({ queryKey: ["themes"] });
    },
    [me?.actor.id, queryClient],
  );

  return (
    <ThemeContext.Provider
      value={{
        theme,
        previewing,
        mode,
        setMode,
        preview: setPreviewing,
        endPreview: () => setPreviewing(null),
        activate,
      }}
    >
      {children}
    </ThemeContext.Provider>
  );
}

export function useTheme(): ThemeContextValue {
  const value = useContext(ThemeContext);
  if (!value) throw new Error("useTheme must be used inside ThemeProvider");
  return value;
}
