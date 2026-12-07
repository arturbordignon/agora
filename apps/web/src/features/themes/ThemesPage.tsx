import { useMutation, useQuery } from "@tanstack/react-query";
import { BadgeCheck, Check, Palette, Plus, ShieldCheck } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router";

import { Money } from "../../components/Money";
import { PageHeader, Tab } from "../../components/PageHeader";
import { Button } from "../../components/ui/button";
import { Badge, Empty, ErrorNote, Loading } from "../../components/ui/notice";
import { api, errorMessage, newIdempotencyKey } from "../../lib/api";
import { humanize } from "../../lib/format";
import { useMe } from "../../lib/session";
import { useTheme } from "./ThemeProvider";
import { ThemePreview } from "./ThemePreview";
import { useThemes, type LibraryItem, type Theme } from "./queries";

type Filter = "all" | "free" | "paid" | "yours";

export function TrustBadge({ theme }: { theme: Theme }) {
  if (theme.trust === "official") {
    return (
      <Badge tone="accent">
        <BadgeCheck className="size-3" aria-hidden /> Official
      </Badge>
    );
  }
  if (theme.trust === "reviewed") {
    return (
      <Badge tone="neutral">
        <ShieldCheck className="size-3" aria-hidden /> Reviewed
      </Badge>
    );
  }
  return <Badge tone="neutral">{humanize(theme.status)}</Badge>;
}

/** Use, get or buy a theme. The server decides; this only routes the result. */
export function useThemeAction(theme: Theme) {
  const { activate } = useTheme();
  return useMutation({
    mutationFn: async () => {
      if (theme.usable) return activate(theme.slug);
      const result = await api.post<{ checkout_url: string | null }>(
        `/v1/themes/${theme.slug}/acquire`,
        undefined,
        theme.price_minor > 0 ? { "Idempotency-Key": newIdempotencyKey() } : undefined,
      );
      if (result.checkout_url) {
        window.location.assign(result.checkout_url);
        return;
      }
      return activate(theme.slug);
    },
  });
}

export function ThemeActionButton({ theme, signedIn }: { theme: Theme; signedIn: boolean }) {
  const action = useThemeAction(theme);
  if (!signedIn) {
    return (
      <Link
        to="/sign-in"
        className="inline-flex h-8 items-center rounded-md px-3 text-[13px] font-semibold text-accent hover:bg-surface"
      >
        Sign in to use
      </Link>
    );
  }
  if (theme.active) {
    return (
      <span className="inline-flex h-8 items-center gap-1.5 px-2 text-[13px] font-semibold text-accent">
        <Check className="size-4" aria-hidden /> In use
      </span>
    );
  }
  const label = theme.usable || theme.price_minor === 0 ? "Use theme" : "Buy";
  return (
    <span className="inline-flex flex-col items-end gap-1">
      <Button size="sm" onClick={() => action.mutate()} disabled={action.isPending}>
        {label}
      </Button>
      {action.error ? (
        <span className="text-xs text-danger">{errorMessage(action.error)}</span>
      ) : null}
    </span>
  );
}

function ThemeCard({ theme, signedIn }: { theme: Theme; signedIn: boolean }) {
  const { preview } = useTheme();
  const [variant, setVariant] = useState<"light" | "dark">("light");
  return (
    <article className="group flex flex-col gap-3">
      <div className="relative">
        <Link to={`/themes/${theme.slug}`} aria-label={`${theme.name} details`}>
          <ThemePreview
            tokens={theme.tokens}
            variant={variant}
            className="transition-shadow group-hover:shadow-[0_6px_24px_rgb(0_0_0/0.14)]"
          />
        </Link>
      </div>
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <div className="flex items-center gap-2">
            <Link to={`/themes/${theme.slug}`} className="truncate font-semibold hover:underline">
              {theme.name}
            </Link>
            <TrustBadge theme={theme} />
          </div>
          <p className="mt-0.5 truncate text-[13px] text-muted">
            {theme.creator ? `by @${theme.creator.handle}` : "by AGORA"}
          </p>
        </div>
        <div className="shrink-0 text-right">
          {theme.price_minor > 0 ? (
            <Money minor={theme.price_minor} currency={theme.currency} size="sm" />
          ) : (
            <span className="text-[15px] font-semibold text-muted">Free</span>
          )}
        </div>
      </div>
      <div className="flex items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <Button
            size="sm"
            variant="secondary"
            onClick={() => preview({ slug: theme.slug, name: theme.name, tokens: theme.tokens })}
          >
            Try it
          </Button>
          <div
            role="group"
            aria-label="Preview mode"
            className="flex rounded-md border border-line p-0.5 text-[11px] font-semibold"
          >
            {(["light", "dark"] as const).map((v) => (
              <button
                key={v}
                onClick={() => setVariant(v)}
                aria-pressed={variant === v}
                className={`rounded-sm px-2 py-1 ${variant === v ? "bg-ink text-ground" : "text-muted hover:text-ink"}`}
              >
                {humanize(v)}
              </button>
            ))}
          </div>
        </div>
        <ThemeActionButton theme={theme} signedIn={signedIn} />
      </div>
    </article>
  );
}

export function ThemesPage() {
  const { data: me } = useMe();
  const [filter, setFilter] = useState<Filter>("all");
  const store = useThemes(filter === "free" || filter === "paid" ? filter : undefined);
  const library = useQuery({
    queryKey: ["themes", "library"],
    queryFn: () => api.get<LibraryItem[]>("/v1/me/themes"),
    enabled: Boolean(me) && filter === "yours",
  });
  const themes =
    filter === "yours" ? (library.data ?? []).map((item) => item.theme) : (store.data ?? []);
  const loading = filter === "yours" ? library.isLoading : store.isLoading;
  const error = filter === "yours" ? library.error : store.error;

  const filters: Array<[Filter, string]> = [
    ["all", "All themes"],
    ["free", "Free"],
    ["paid", "Paid"],
  ];
  if (me) filters.push(["yours", "Yours"]);

  return (
    <div>
      <PageHeader
        title="Themes"
        description="Change how AGORA looks. Anyone can design a theme and sell it here."
        actions={
          <Link
            to="/themes/new"
            className="inline-flex h-10 items-center gap-2 rounded-md bg-accent px-4 text-sm font-semibold text-on-accent hover:brightness-110"
          >
            <Plus className="size-4" aria-hidden /> Make a theme
          </Link>
        }
        tabs={filters.map(([value, label]) => (
          <Tab key={value} selected={filter === value} onClick={() => setFilter(value)}>
            {label}
          </Tab>
        ))}
      />
      <div className="py-6">
        {loading ? (
          <Loading />
        ) : error ? (
          <ErrorNote>{errorMessage(error)}</ErrorNote>
        ) : themes.length === 0 ? (
          <Empty icon={<Palette className="size-6" />} title="No themes here yet">
            {filter === "paid" ? (
              "Paid themes appear after the founder reviews them."
            ) : (
              <Link to="/themes/new" className="font-semibold text-accent">
                Design the first one
              </Link>
            )}
          </Empty>
        ) : (
          <div className="grid gap-x-6 gap-y-9 sm:grid-cols-2">
            {themes.map((theme) => (
              <ThemeCard key={theme.id} theme={theme} signedIn={Boolean(me)} />
            ))}
          </div>
        )}
        <section className="mt-12 border-t border-line pt-8">
          <h2 className="text-lg font-bold">How selling a theme works</h2>
          <ol className="mt-4 grid gap-5 text-sm sm:grid-cols-3">
            {[
              [
                "Design it",
                "Pick colours, fonts, corners and density. AGORA checks that text stays readable in light and dark.",
              ],
              [
                "Submit it",
                "The founder reviews it before it is listed. Themes are data only, so they cannot track or harm anyone.",
              ],
              [
                "Get paid",
                "Buyers pay through the payment provider. Your share shows in Earnings, like a bounty.",
              ],
            ].map(([title, text], index) => (
              <li key={title} className="space-y-1.5">
                <span className="inline-flex size-6 items-center justify-center rounded-full bg-accent text-xs font-bold text-on-accent">
                  {index + 1}
                </span>
                <p className="font-semibold">{title}</p>
                <p className="leading-relaxed text-muted">{text}</p>
              </li>
            ))}
          </ol>
        </section>
      </div>
    </div>
  );
}
