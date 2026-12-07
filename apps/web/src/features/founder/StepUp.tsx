import { useQueryClient } from "@tanstack/react-query";
import { createContext, useCallback, useContext, useRef, useState, type ReactNode } from "react";

import { Button } from "../../components/ui/button";
import { TextField } from "../../components/ui/field";
import { ErrorNote } from "../../components/ui/notice";
import { api, ApiError, errorMessage } from "../../lib/api";

type Runner = <T>(action: () => Promise<T>) => Promise<T>;

const StepUpContext = createContext<Runner | null>(null);

/**
 * Runs founder actions. When the server answers `step_up_required`, asks for
 * the password and a two-factor code, confirms them, and retries once.
 */
export function StepUpProvider({ children }: { children: ReactNode }) {
  const queryClient = useQueryClient();
  const [open, setOpen] = useState(false);
  const [password, setPassword] = useState("");
  const [code, setCode] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const pending = useRef<{ resolve: () => void; reject: (e: unknown) => void } | null>(null);

  const run: Runner = useCallback(async (action) => {
    try {
      return await action();
    } catch (err) {
      if (!(err instanceof ApiError) || err.code !== "step_up_required") throw err;
      await new Promise<void>((resolve, reject) => {
        pending.current = { resolve, reject };
        setOpen(true);
      });
      return action();
    }
  }, []);

  async function confirm() {
    setBusy(true);
    setError(null);
    try {
      await api.post("/v1/auth/step-up", { password, code });
      await queryClient.invalidateQueries({ queryKey: ["me"] });
      setOpen(false);
      setPassword("");
      setCode("");
      pending.current?.resolve();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  function cancel() {
    setOpen(false);
    pending.current?.reject(new Error("Confirmation cancelled."));
  }

  return (
    <StepUpContext.Provider value={run}>
      {children}
      {open ? (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-ink/40 p-4">
          <div
            role="dialog"
            aria-modal="true"
            aria-labelledby="step-up-title"
            className="w-full max-w-sm space-y-4 rounded-lg bg-surface p-6 shadow-xl"
          >
            <h2 id="step-up-title" className="text-xl font-semibold">
              Confirm it's you
            </h2>
            <p className="text-sm text-muted">
              Founder actions need your password and a code from your authenticator app. This lasts
              a few minutes.
            </p>
            <TextField
              label="Password"
              type="password"
              autoComplete="current-password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
            />
            <TextField
              label="Authenticator code"
              inputMode="numeric"
              autoComplete="one-time-code"
              value={code}
              onChange={(e) => setCode(e.target.value)}
            />
            <ErrorNote>{error}</ErrorNote>
            <div className="flex justify-end gap-2">
              <Button variant="secondary" onClick={cancel}>
                Cancel
              </Button>
              <Button onClick={confirm} disabled={busy || !password || code.length < 6}>
                Confirm
              </Button>
            </div>
          </div>
        </div>
      ) : null}
    </StepUpContext.Provider>
  );
}

export function useFounderAction(): Runner {
  const run = useContext(StepUpContext);
  if (!run) throw new Error("useFounderAction must be used inside StepUpProvider");
  return run;
}
