import { useMutation, useQuery } from "@tanstack/react-query";
import { CircleCheck } from "lucide-react";
import { useEffect, useState } from "react";
import { useNavigate, useParams } from "react-router";

import { PageHeader, Tab } from "../../components/PageHeader";
import { Button } from "../../components/ui/button";
import { SelectField, TextArea, TextField } from "../../components/ui/field";
import { ErrorNote, Loading } from "../../components/ui/notice";
import { api, errorMessage } from "../../lib/api";
import { formatMoney, humanize, parseMoney } from "../../lib/format";
import type { ThemeTokens } from "../../lib/theme";
import { ThemePreview } from "./ThemePreview";
import { useThemeDetail, useThemeSchema, useThemes, type Theme } from "./queries";

interface Validation {
  valid: boolean;
  problems: string[];
}

function useDebounced<T>(value: T, ms: number): T {
  const [debounced, setDebounced] = useState(value);
  useEffect(() => {
    const id = setTimeout(() => setDebounced(value), ms);
    return () => clearTimeout(id);
  }, [value, ms]);
  return debounced;
}

export function NewThemePage() {
  const { data: themes } = useThemes();
  const start = themes?.find((theme) => theme.slug === "azulejo") ?? themes?.[0];
  if (!start) return <Loading />;
  return <ThemeEditor initial={start} mode="create" />;
}

export function EditThemePage() {
  const { slug = "" } = useParams();
  const { data } = useThemeDetail(slug);
  if (!data) return <Loading />;
  return <ThemeEditor initial={data} mode="edit" />;
}

function ThemeEditor({ initial, mode }: { initial: Theme; mode: "create" | "edit" }) {
  const navigate = useNavigate();
  const schema = useThemeSchema();
  const { data: official } = useThemes("free");
  const [tokens, setTokens] = useState<ThemeTokens>(structuredClone(initial.tokens));
  const [name, setName] = useState(mode === "edit" ? initial.name : "");
  const [slug, setSlug] = useState(mode === "edit" ? initial.slug : "");
  const [summary, setSummary] = useState(mode === "edit" ? initial.summary : "");
  const [price, setPrice] = useState(
    mode === "edit" && initial.price_minor > 0 ? String(initial.price_minor / 100) : "",
  );
  const [variant, setVariant] = useState<"light" | "dark">("light");
  const priceMinor = price.trim() === "" ? 0 : parseMoney(price, initial.currency);

  const checked = useDebounced(tokens, 300);
  const validation = useQuery({
    queryKey: ["themes", "validate", checked],
    queryFn: () => api.post<Validation>("/v1/themes/validate", { tokens: checked }),
  });

  const save = useMutation({
    mutationFn: () => {
      const body = { name, summary, tokens, price_minor: priceMinor ?? 0 };
      return mode === "create"
        ? api.post<Theme>("/v1/themes", { ...body, slug })
        : api.patch<Theme>(`/v1/themes/${initial.slug}`, body);
    },
    onSuccess: (theme) => navigate(`/themes/${theme.slug}`),
  });

  function setColor(nameKey: string, value: string) {
    setTokens((current) => ({
      ...current,
      [variant]: { ...current[variant], [nameKey]: value.toLowerCase() },
    }));
  }

  const colors = schema.data?.colors ?? {};

  return (
    <div>
      <PageHeader
        title={mode === "create" ? "Make a theme" : `Edit ${initial.name}`}
        description="Every setting is checked so text stays readable in light and dark."
      />
      <form
        className="flex flex-col gap-10 py-6"
        onSubmit={(e) => {
          e.preventDefault();
          save.mutate();
        }}
      >
        <div className="space-y-8">
          <section className="space-y-4">
            <TextField
              label="Name"
              value={name}
              onChange={(e) => setName(e.target.value)}
              required
              maxLength={60}
            />
            {mode === "create" ? (
              <TextField
                label="Address"
                hint="Lowercase letters, digits and dashes. It becomes /themes/your-address."
                value={slug}
                onChange={(e) => setSlug(e.target.value.toLowerCase())}
                required
              />
            ) : null}
            <TextArea
              label="Description"
              value={summary}
              onChange={(e) => setSummary(e.target.value)}
              maxLength={500}
            />
            <TextField
              label={`Price in ${initial.currency}`}
              inputMode="decimal"
              placeholder="Free"
              value={price}
              onChange={(e) => setPrice(e.target.value)}
              hint={
                priceMinor === null
                  ? "Use a number like 15 or 15,90, or leave empty for free."
                  : priceMinor > 0
                    ? `Buyers pay ${formatMoney(priceMinor, initial.currency)}.`
                    : "Free themes can be used by anyone once listed."
              }
            />
            {mode === "create" && official ? (
              <SelectField
                label="Start from"
                defaultValue=""
                onChange={(e) => {
                  const source = official.find((t) => t.slug === e.target.value);
                  if (source) setTokens(structuredClone(source.tokens));
                }}
              >
                <option value="" disabled>
                  Choose a theme to copy its settings
                </option>
                {official.map((t) => (
                  <option key={t.slug} value={t.slug}>
                    {t.name}
                  </option>
                ))}
              </SelectField>
            ) : null}
          </section>

          <section className="space-y-4">
            <h2 className="text-lg font-bold">Type and shape</h2>
            <div className="grid gap-4 sm:grid-cols-2">
              <SelectField
                label="Text font"
                value={tokens.font_body}
                onChange={(e) => setTokens({ ...tokens, font_body: e.target.value })}
              >
                {Object.entries(schema.data?.fonts ?? {}).map(([key, label]) => (
                  <option key={key} value={key}>
                    {label}
                  </option>
                ))}
              </SelectField>
              <SelectField
                label="Heading font"
                value={tokens.font_display}
                onChange={(e) => setTokens({ ...tokens, font_display: e.target.value })}
              >
                {Object.entries(schema.data?.fonts ?? {}).map(([key, label]) => (
                  <option key={key} value={key}>
                    {label}
                  </option>
                ))}
              </SelectField>
              <SelectField
                label="Corners"
                value={tokens.radius}
                onChange={(e) => setTokens({ ...tokens, radius: e.target.value })}
              >
                {(schema.data?.radii ?? []).map((r) => (
                  <option key={r} value={r}>
                    {humanize(r)}
                  </option>
                ))}
              </SelectField>
              <SelectField
                label="Density"
                value={tokens.density}
                onChange={(e) => setTokens({ ...tokens, density: e.target.value })}
              >
                {(schema.data?.densities ?? []).map((d) => (
                  <option key={d} value={d}>
                    {humanize(d)}
                  </option>
                ))}
              </SelectField>
            </div>
          </section>

          <section className="space-y-4">
            <div className="flex items-center justify-between border-b border-line">
              <h2 className="pb-3 text-lg font-bold">Colours</h2>
              <div role="tablist" className="flex">
                {(["light", "dark"] as const).map((v) => (
                  <Tab key={v} selected={variant === v} onClick={() => setVariant(v)}>
                    {humanize(v)}
                  </Tab>
                ))}
              </div>
            </div>
            <div className="grid gap-x-6 gap-y-3 sm:grid-cols-2">
              {Object.entries(colors).map(([key, description]) => (
                <label key={key} className="flex items-center gap-3">
                  <input
                    type="color"
                    value={tokens[variant][key] ?? "#000000"}
                    onChange={(e) => setColor(key, e.target.value)}
                    className="size-10 shrink-0 cursor-pointer rounded-md border border-line bg-transparent p-0.5"
                  />
                  <span className="min-w-0">
                    <span className="block text-sm font-semibold">{humanize(key)}</span>
                    <span className="block truncate text-xs text-muted">{description}</span>
                  </span>
                  <input
                    aria-label={`${humanize(key)} hex value`}
                    value={tokens[variant][key] ?? ""}
                    onChange={(e) => setColor(key, e.target.value)}
                    className="ml-auto w-[5.5rem] rounded-sm border border-line bg-ground px-2 py-1 font-mono text-xs"
                  />
                </label>
              ))}
            </div>
          </section>
        </div>

        <aside className="order-first grid gap-6 sm:grid-cols-[1.4fr_1fr] sm:items-start">
          <ThemePreview tokens={tokens} variant={variant} />
          <div className="space-y-4">
            <div aria-live="polite">
              {validation.data?.valid ? (
                <p className="flex items-center gap-2 text-sm font-semibold text-agent">
                  <CircleCheck className="size-4" aria-hidden /> Readable in light and dark
                </p>
              ) : validation.data ? (
                <div className="space-y-1.5">
                  <p className="text-sm font-semibold text-danger">Fix these before saving</p>
                  <ul className="space-y-1 text-[13px] text-danger">
                    {validation.data.problems.map((problem) => (
                      <li key={problem}>{problem}</li>
                    ))}
                  </ul>
                </div>
              ) : null}
            </div>
            <ErrorNote>{save.error ? errorMessage(save.error) : null}</ErrorNote>
            <Button
              type="submit"
              className="w-full"
              disabled={save.isPending || !validation.data?.valid || priceMinor === null || !name}
            >
              {mode === "create" ? "Save draft" : "Save changes"}
            </Button>
            <p className="text-xs leading-relaxed text-muted">
              Drafts are private. Submit from the theme's page when you want it listed.
            </p>
          </div>
        </aside>
      </form>
    </div>
  );
}
