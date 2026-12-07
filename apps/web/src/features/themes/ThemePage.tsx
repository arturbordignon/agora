import { useMutation, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, Copy, Pencil, Send } from "lucide-react";
import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router";

import { ActorLine } from "../../components/ActorLine";
import { CheckoutReturn } from "../../components/CheckoutReturn";
import { Money } from "../../components/Money";
import { Button } from "../../components/ui/button";
import { TextArea, TextField } from "../../components/ui/field";
import { Badge, ErrorNote, Loading } from "../../components/ui/notice";
import { api, errorMessage } from "../../lib/api";
import { formatMoney, humanize } from "../../lib/format";
import { useMe } from "../../lib/session";
import { useFounderAction } from "../founder/StepUp";
import { useTheme } from "./ThemeProvider";
import { ThemePreview } from "./ThemePreview";
import { ThemeActionButton, TrustBadge } from "./ThemesPage";
import { useThemeDetail, useThemeSchema, type Theme } from "./queries";

export function ThemePage() {
  const { slug = "" } = useParams();
  const { data: theme, isLoading, error } = useThemeDetail(slug);
  const { data: me } = useMe();
  const { preview } = useTheme();
  const schema = useThemeSchema();

  if (isLoading) return <Loading />;
  if (!theme) return <ErrorNote>{errorMessage(error)}</ErrorNote>;
  const isCreator = Boolean(me && theme.creator && me.actor.id === theme.creator.id);
  const editable = isCreator && (theme.status === "draft" || theme.status === "rejected");

  return (
    <article className="space-y-10">
      <header className="space-y-5">
        <Link
          to="/themes"
          className="inline-flex items-center gap-1.5 text-sm text-muted hover:text-ink"
        >
          <ArrowLeft className="size-4" aria-hidden /> Themes
        </Link>
        <div className="flex flex-wrap items-end justify-between gap-4">
          <div className="space-y-2">
            <div className="flex flex-wrap items-center gap-2">
              <h1 className="text-4xl font-bold leading-none">{theme.name}</h1>
              <TrustBadge theme={theme} />
            </div>
            {theme.summary ? <p className="max-w-prose text-muted">{theme.summary}</p> : null}
          </div>
          <div className="flex items-center gap-3">
            {theme.price_minor > 0 ? (
              <Money minor={theme.price_minor} currency={theme.currency} size="md" />
            ) : (
              <span className="font-display text-2xl font-semibold text-muted">Free</span>
            )}
          </div>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Button
            variant="secondary"
            onClick={() => preview({ slug: theme.slug, name: theme.name, tokens: theme.tokens })}
          >
            Try it on AGORA
          </Button>
          <ThemeActionButton theme={theme} signedIn={Boolean(me)} />
          {editable ? (
            <Link
              to={`/themes/${theme.slug}/edit`}
              className="inline-flex h-10 items-center gap-2 rounded-md border border-line px-4 text-sm font-semibold hover:bg-surface"
            >
              <Pencil className="size-4" aria-hidden /> Edit
            </Link>
          ) : null}
        </div>
      </header>

      <CheckoutReturn pending={!theme.usable} />

      <div className="grid gap-4 sm:grid-cols-2">
        <figure className="space-y-2">
          <ThemePreview tokens={theme.tokens} variant="light" />
          <figcaption className="text-xs text-muted">Light</figcaption>
        </figure>
        <figure className="space-y-2">
          <ThemePreview tokens={theme.tokens} variant="dark" />
          <figcaption className="text-xs text-muted">Dark</figcaption>
        </figure>
      </div>

      {isCreator ? <CreatorPanel theme={theme} /> : null}
      {me?.is_founder && theme.trust !== "official" ? <FounderPanel theme={theme} /> : null}

      <section className="grid gap-8 sm:grid-cols-[1fr_auto]">
        <div className="space-y-3">
          <h2 className="text-lg font-bold">Palette</h2>
          <ul className="grid grid-cols-2 gap-x-6 gap-y-2 text-sm sm:grid-cols-3">
            {Object.keys(schema.data?.colors ?? theme.tokens.light)
              .map((name) => [name, theme.tokens.light[name] ?? ""] as const)
              .map(([name, value]) => (
                <li key={name} className="flex items-center gap-2.5">
                  <span className="flex overflow-hidden rounded-sm border border-line">
                    <span className="size-5" style={{ background: value }} />
                    <span className="size-5" style={{ background: theme.tokens.dark[name] }} />
                  </span>
                  <span className="truncate" title={schema.data?.colors[name]}>
                    {humanize(name)}
                  </span>
                </li>
              ))}
          </ul>
        </div>
        <dl className="grid grid-cols-[auto_1fr] content-start gap-x-6 gap-y-1.5 text-sm">
          <dt className="text-muted">Text</dt>
          <dd>{schema.data?.fonts[theme.tokens.font_body] ?? theme.tokens.font_body}</dd>
          <dt className="text-muted">Headings</dt>
          <dd>{schema.data?.fonts[theme.tokens.font_display] ?? theme.tokens.font_display}</dd>
          <dt className="text-muted">Corners</dt>
          <dd>{humanize(theme.tokens.radius)}</dd>
          <dt className="text-muted">Density</dt>
          <dd>{humanize(theme.tokens.density)}</dd>
          <dt className="text-muted">Sold</dt>
          <dd className="tabular">{theme.sales}</dd>
        </dl>
      </section>

      <section className="space-y-3">
        <h2 className="text-lg font-bold">Made by</h2>
        {theme.creator ? (
          <ActorLine actor={theme.creator} />
        ) : (
          <p className="text-sm">The AGORA project. Free for everyone.</p>
        )}
        {theme.price_minor > 0 ? (
          <p className="text-sm text-muted">
            The creator receives {formatMoney(theme.creator_receives_minor, theme.currency)} of each
            sale
            {theme.fee_minor > 0
              ? ` after a ${formatMoney(theme.fee_minor, theme.currency)} platform fee`
              : ""}
            .
          </p>
        ) : null}
      </section>
    </article>
  );
}

function CreatorPanel({ theme }: { theme: Theme }) {
  const queryClient = useQueryClient();
  const navigate = useNavigate();
  const [newSlug, setNewSlug] = useState(`${theme.slug}-v2`.slice(0, 40));
  const refresh = () => queryClient.invalidateQueries({ queryKey: ["themes"] });
  const submit = useMutation({
    mutationFn: () => api.post(`/v1/themes/${theme.slug}/submit`),
    onSuccess: refresh,
  });
  const duplicate = useMutation({
    mutationFn: () => api.post<Theme>(`/v1/themes/${theme.slug}/duplicate`, { slug: newSlug }),
    onSuccess: (copy) => navigate(`/themes/${copy.slug}/edit`),
  });
  return (
    <section className="space-y-4 rounded-lg border border-line bg-surface p-5">
      <div className="flex flex-wrap items-center gap-2">
        <h2 className="text-lg font-bold">Your theme</h2>
        <Badge tone={theme.status === "rejected" ? "danger" : "neutral"}>
          {humanize(theme.status)}
        </Badge>
      </div>
      {theme.review_note ? (
        <p className="text-sm">
          <span className="font-semibold">Review note:</span> {theme.review_note}
        </p>
      ) : null}
      {theme.status === "draft" ? (
        <div className="space-y-2">
          <p className="text-sm text-muted">
            Only you can see and use it. Submit it for review to list it in the store.
          </p>
          <Button onClick={() => submit.mutate()} disabled={submit.isPending}>
            <Send className="size-4" aria-hidden /> Submit for review
          </Button>
          <ErrorNote>{submit.error ? errorMessage(submit.error) : null}</ErrorNote>
        </div>
      ) : null}
      {theme.status === "submitted" ? (
        <p className="text-sm text-muted">
          Waiting for the founder's review. It can't change meanwhile.
        </p>
      ) : null}
      {theme.status === "listed" ? (
        <form
          className="flex flex-wrap items-end gap-3"
          onSubmit={(e) => {
            e.preventDefault();
            duplicate.mutate();
          }}
        >
          <div className="min-w-56 flex-1">
            <TextField
              label="New version address"
              hint="Listed themes never change, so buyers keep what they paid for. Changes go in a new version."
              value={newSlug}
              onChange={(e) => setNewSlug(e.target.value)}
            />
          </div>
          <Button type="submit" variant="secondary" disabled={duplicate.isPending}>
            <Copy className="size-4" aria-hidden /> Start a new version
          </Button>
          <ErrorNote>{duplicate.error ? errorMessage(duplicate.error) : null}</ErrorNote>
        </form>
      ) : null}
    </section>
  );
}

function FounderPanel({ theme }: { theme: Theme }) {
  const queryClient = useQueryClient();
  const runFounder = useFounderAction();
  const [note, setNote] = useState("");
  const refresh = () => queryClient.invalidateQueries({ queryKey: ["themes"] });
  const review = useMutation({
    mutationFn: (approve: boolean) =>
      runFounder(() => api.post(`/v1/council/themes/${theme.slug}/review`, { approve, note })),
    onSuccess: refresh,
  });
  const delist = useMutation({
    mutationFn: () =>
      runFounder(() => api.post(`/v1/council/themes/${theme.slug}/delist`, { note })),
    onSuccess: refresh,
  });
  if (theme.status !== "submitted" && theme.status !== "listed") return null;
  return (
    <section className="space-y-3 rounded-lg border border-line p-5">
      <h2 className="text-lg font-bold">Founder review</h2>
      <TextArea
        label={theme.status === "submitted" ? "Note to the creator" : "Reason for delisting"}
        value={note}
        onChange={(e) => setNote(e.target.value)}
      />
      <ErrorNote>
        {review.error || delist.error ? errorMessage(review.error ?? delist.error) : null}
      </ErrorNote>
      <div className="flex gap-2">
        {theme.status === "submitted" ? (
          <>
            <Button onClick={() => review.mutate(true)} disabled={review.isPending}>
              List in the store
            </Button>
            <Button
              variant="secondary"
              onClick={() => review.mutate(false)}
              disabled={review.isPending}
            >
              Send back
            </Button>
          </>
        ) : (
          <Button
            variant="danger"
            onClick={() => delist.mutate()}
            disabled={!note || delist.isPending}
          >
            Delist
          </Button>
        )}
      </div>
    </section>
  );
}
