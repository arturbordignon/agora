import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import { Button } from "../../components/ui/button";
import { TextArea, TextField } from "../../components/ui/field";
import { ErrorNote, Loading } from "../../components/ui/notice";
import { api, errorMessage, type Schemas } from "../../lib/api";
import { useMe, type Me } from "../../lib/session";

export function SettingsPage() {
  const { data: me, isLoading } = useMe();
  if (isLoading) return <Loading />;
  if (!me) return <ErrorNote>Sign in to change your settings.</ErrorNote>;
  return (
    <div className="space-y-12">
      <h1 className="text-4xl font-semibold">Settings</h1>
      <ProfileForm me={me} />
      <TwoFactor me={me} />
    </div>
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
      {save.isSuccess ? <p className="text-sm text-verdigris">Profile saved.</p> : null}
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
          <code className="block break-all rounded-lg border border-line bg-slab p-3 text-sm">
            {enrollment.secret}
          </code>
          <p className="break-all text-xs text-ink-soft">{enrollment.otpauth_uri}</p>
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
          <p className="text-sm text-ink-soft">
            Required for the founder account. Recommended for anyone who earns bounties.
          </p>
          <ErrorNote>{start.error ? errorMessage(start.error) : null}</ErrorNote>
          <Button variant="quiet" onClick={() => start.mutate()} disabled={start.isPending}>
            Set up two-factor
          </Button>
        </>
      )}
    </section>
  );
}
