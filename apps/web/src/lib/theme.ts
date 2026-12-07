/**
 * Applies theme tokens to the document.
 *
 * Tokens come from the server (GET /v1/theme). The last theme is cached in
 * localStorage and applied before React renders, so a reload never flashes
 * the wrong colours. Light or dark is a separate, per-device choice.
 */

export type Mode = "system" | "light" | "dark";

export interface ThemeTokens {
  light: Record<string, string>;
  dark: Record<string, string>;
  font_body: string;
  font_display: string;
  radius: string;
  density: string;
}

export interface ActiveTheme {
  slug: string;
  name: string;
  tokens: ThemeTokens;
}

const THEME_KEY = "agora-theme-v2";
const MODE_KEY = "agora-mode";

const FONT_STACKS: Record<string, string> = {
  system: 'ui-sans-serif, system-ui, -apple-system, "Segoe UI", sans-serif',
  "public-sans": '"Public Sans Variable", ui-sans-serif, system-ui, sans-serif',
  bricolage: '"Bricolage Grotesque Variable", ui-sans-serif, system-ui, sans-serif',
  serif: 'ui-serif, "Iowan Old Style", "Palatino Linotype", Georgia, serif',
  mono: 'ui-monospace, "SF Mono", "Cascadia Code", Menlo, monospace',
};

const SOFT_RADII: [string, string, string] = ["6px", "10px", "16px"];
const RADII: Record<string, [string, string, string]> = {
  sharp: ["2px", "3px", "4px"],
  soft: SOFT_RADII,
  round: ["10px", "16px", "26px"],
};

const SYSTEM_STACK = 'ui-sans-serif, system-ui, -apple-system, "Segoe UI", sans-serif';

export function fontStack(key: string): string {
  return FONT_STACKS[key] ?? SYSTEM_STACK;
}

export function currentMode(): Mode {
  const stored = localStorage.getItem(MODE_KEY);
  return stored === "light" || stored === "dark" ? stored : "system";
}

export function resolvedVariant(mode: Mode): "light" | "dark" {
  if (mode !== "system") return mode;
  return matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
}

/** CSS custom properties for a theme variant, usable on any element (previews too). */
export function themeStyle(tokens: ThemeTokens, variant: "light" | "dark"): Record<string, string> {
  const style: Record<string, string> = {};
  for (const [name, value] of Object.entries(tokens[variant])) {
    style[`--t-${name.replace(/_/g, "-")}`] = value;
  }
  const [sm, md, lg] = RADII[tokens.radius] ?? SOFT_RADII;
  style["--t-radius-sm"] = sm;
  style["--t-radius-md"] = md;
  style["--t-radius-lg"] = lg;
  style["--t-font-body"] = fontStack(tokens.font_body);
  style["--t-font-display"] = fontStack(tokens.font_display);
  style["--t-space"] = tokens.density === "compact" ? "0.8" : "1";
  return style;
}

export function applyTokens(tokens: ThemeTokens, mode: Mode = currentMode()): void {
  const variant = resolvedVariant(mode);
  const root = document.documentElement;
  for (const [key, value] of Object.entries(themeStyle(tokens, variant))) {
    root.style.setProperty(key, value);
  }
  root.style.colorScheme = variant;
  root.dataset.variant = variant;
}

export function cacheTheme(theme: ActiveTheme): void {
  localStorage.setItem(THEME_KEY, JSON.stringify(theme));
}

export function cachedTheme(): ActiveTheme | null {
  try {
    const raw = localStorage.getItem(THEME_KEY);
    return raw ? (JSON.parse(raw) as ActiveTheme) : null;
  } catch {
    return null;
  }
}

export function setMode(mode: Mode): void {
  if (mode === "system") localStorage.removeItem(MODE_KEY);
  else localStorage.setItem(MODE_KEY, mode);
}
