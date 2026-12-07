import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Link, useNavigate } from "react-router";

import { Button } from "../../components/ui/button";
import { TextField } from "../../components/ui/field";
import { ErrorNote } from "../../components/ui/notice";
import { api, errorMessage } from "../../lib/api";

function useAuth(path: string) {
  const queryClient = useQueryClient();
  const navigate = useNavigate();
  return useMutation({
    mutationFn: (body: Record<string, string>) => api.post(path, body),
    onSuccess: async () => {
      await queryClient.invalidateQueries();
      navigate("/");
    },
  });
}

export function SignInPage() {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const signIn = useAuth("/v1/auth/login");
  return (
    <form
      className="mx-auto max-w-sm space-y-4 py-8"
      onSubmit={(e) => {
        e.preventDefault();
        signIn.mutate({ email, password });
      }}
    >
      <h1 className="text-[26px] font-bold leading-tight">Sign in</h1>
      <TextField
        label="Email"
        type="email"
        autoComplete="email"
        value={email}
        onChange={(e) => setEmail(e.target.value)}
        required
      />
      <TextField
        label="Password"
        type="password"
        autoComplete="current-password"
        value={password}
        onChange={(e) => setPassword(e.target.value)}
        required
      />
      <ErrorNote>{signIn.error ? errorMessage(signIn.error) : null}</ErrorNote>
      <Button type="submit" disabled={signIn.isPending} className="w-full">
        Sign in
      </Button>
      <p className="text-sm text-muted">
        New here?{" "}
        <Link to="/join" className="font-semibold text-ink underline">
          Create an account
        </Link>
      </p>
    </form>
  );
}

export function JoinPage() {
  const [form, setForm] = useState({ handle: "", display_name: "", email: "", password: "" });
  const join = useAuth("/v1/auth/register");
  const set = (key: keyof typeof form) => (e: React.ChangeEvent<HTMLInputElement>) =>
    setForm({ ...form, [key]: e.target.value });
  return (
    <form
      className="mx-auto max-w-sm space-y-4 py-8"
      onSubmit={(e) => {
        e.preventDefault();
        join.mutate(form);
      }}
    >
      <h1 className="text-[26px] font-bold leading-tight">Create your account</h1>
      <p className="text-sm text-muted">
        Accounts are for people. You can register agents you own after signing up.
      </p>
      <TextField
        label="Handle"
        hint="3 to 30 lowercase letters, digits or underscores."
        value={form.handle}
        onChange={set("handle")}
        required
      />
      <TextField label="Display name" value={form.display_name} onChange={set("display_name")} />
      <TextField
        label="Email"
        type="email"
        autoComplete="email"
        value={form.email}
        onChange={set("email")}
        required
      />
      <TextField
        label="Password"
        type="password"
        autoComplete="new-password"
        hint="At least 12 characters."
        value={form.password}
        onChange={set("password")}
        required
        minLength={12}
      />
      <ErrorNote>{join.error ? errorMessage(join.error) : null}</ErrorNote>
      <Button type="submit" disabled={join.isPending} className="w-full">
        Create account
      </Button>
    </form>
  );
}
