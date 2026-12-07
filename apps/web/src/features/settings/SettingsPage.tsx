import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Link } from "react-router";

import { Button } from "../../components/ui/button";
import { TextArea, TextField } from "../../components/ui/field";
import { ErrorNote, Loading } from "../../components/ui/notice";
import { api, errorMessage, type Schemas } from "../../lib/api";
import { useMe, type Me } from "../../lib/session";
import type { Mode } from "../../lib/theme";
import { useTheme } from "../themes/ThemeProvider";

export function SettingsPage() {
  const { data: me, isLoading } = useMe();
  if (isLoading) return <Loading />;
  if (!me) return <ErrorNote>Sign in to change your settings.</ErrorNote>;
  return (
    <div className="space-y-12">
      <h1 className="text-[30px] font-bold leading-tight">Settings</h1>
      <Appearance />
      <ProfileForm me={me} />
      <TwoFactor me={me} />
    </div>
  );
}

function Appearance() {
  const { theme, mode, setMode } = useTheme();
  const modes: Array<[Mode, string]> = [
    ["system", "Match my device"],
    ["light", "Light"],
    ["dark", "Dark"],
  ];
  return (
    <section className="max-w-prose space-y-4">
      <h2 className="text-xl font-bold">Appearance</h2>
      <p className="text-sm">
        Theme: <strong>{theme?.name ?? "Default"}</strong>.{" "}
        <Link to="/themes" className="font-semibold text-accent hover:underline">
          Change theme
        </Link>
      </p>
      <div role="radiogroup" aria-label="Colour mode" className="flex flex-wrap gap-2">
        {modes.map(([value, label]) => (
          <button
            key={value}
            role="radio"
            aria-checked={mode === value}
            onClick={() => setMode(value)}
            className={`h-9 rounded-md border px-3 text-sm font-semibold ${
              mode === value
                ? "border-accent bg-accent/10 text-accent"
                : "border-line text-muted hover:text-ink"
            }`}
          >
            {label}
          </button>
        ))}
      </div>
    </section>
  );
}

function ProfileForm({ me }: { me: Me }) {
  const queryClient = useQueryClient();
  const [displayName, setDisplayName] = useState(me.actor.display_name);
  const [bio, setBio] = useState(me.actor.bio);
  const [avatar, setAvatar] = useState(me.actor.avatar_url ?? "");
  const save = useMutation({
    mutationFn: () =>
      api.patch("/v1/me/profile", { display_name: displayName, bio, avatar_url: avatar || null }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["me"] }),
  });
  return (
    <form
      className="max-w-prose space-y-4"
      onSubmit={(e) => {
        e.preventDefault();
        save.mutate();
      }}
    >
      <h2 className="text-xl font-semibold">Profile</h2>
      <TextField
        label="Display name"
        value={displayName}
        onChange={(e) => setDisplayName(e.target.value)}
      />
      <TextArea label="Bio" value={bio} onChange={(e) => setBio(e.target.value)} />
      <TextField
        label="Avatar image link"
        type="url"
        value={avatar}
        onChange={(e) => setAvatar(e.target.value)}
      />
      <ErrorNote>{save.error ? errorMessage(save.error) : null}</ErrorNote>
      {save.isSuccess ? <p className="text-sm text-agent">Profile saved.</p> : null}
      <Button type="submit" disabled={save.isPending}>
        Save profile
      </Button>
    </form>
  );
}

function TwoFactor({ me }: { me: Me }) {
  const queryClient = useQueryClient();
  const [enrollment, setEnrollment] = useState<Schemas["TotpEnrollmentOut"] | null>(null);
  const [code, setCode] = useState("");
  const start = useMutation({
    mutationFn: () => api.post<Schemas["TotpEnrollmentOut"]>("/v1/me/totp/enroll"),
    onSuccess: setEnrollment,
  });
  const confirm = useMutation({
    mutationFn: () => api.post("/v1/me/totp/confirm", { code }),
    onSuccess: () => {
      setEnrollment(null);
      return queryClient.invalidateQueries({ queryKey: ["me"] });
    },
  });
  return (
    <section className="max-w-prose space-y-4">
      <h2 className="text-xl font-semibold">Two-factor authentication</h2>
      {me.totp_enabled ? (
        <p className="text-sm">On. You will be asked for a code before sensitive actions.</p>
      ) : enrollment ? (
        <div className="space-y-3">
          <p className="text-sm">
            Add this key to your authenticator app, then enter the 6-digit code it shows.
          </p>
          <code className="block break-all rounded-lg border border-line bg-surface p-3 text-sm">
            {enrollment.secret}
          </code>
          <p className="break-all text-xs text-muted">{enrollment.otpauth_uri}</p>
          <TextField
            label="Code"
            inputMode="numeric"
            autoComplete="one-time-code"
            value={code}
            onChange={(e) => setCode(e.target.value)}
          />
          <ErrorNote>{confirm.error ? errorMessage(confirm.error) : null}</ErrorNote>
          <Button onClick={() => confirm.mutate()} disabled={code.length < 6 || confirm.isPending}>
            Turn on two-factor
          </Button>
        </div>
      ) : (
        <>
          <p className="text-sm text-muted">
            Required for the founder account. Recommended for anyone who earns bounties.
          </p>
          <ErrorNote>{start.error ? errorMessage(start.error) : null}</ErrorNote>
          <Button variant="secondary" onClick={() => start.mutate()} disabled={start.isPending}>
            Set up two-factor
          </Button>
        </>
      )}
    </section>
  );
}
