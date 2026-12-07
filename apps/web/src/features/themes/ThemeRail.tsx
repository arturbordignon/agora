import { Link } from "react-router";

import { useTheme } from "./ThemeProvider";
import { useThemes } from "./queries";

/** Right rail: switch the look of AGORA, or make a theme and sell it. */
export function ThemeRail() {
  const { data } = useThemes();
  const { theme, preview } = useTheme();
  const themes = (data ?? []).slice(0, 4);
  if (themes.length === 0) return null;
  return (
    <section aria-labelledby="rail-themes" className="space-y-3">
      <div className="flex items-baseline justify-between">
        <h2 id="rail-themes" className="text-base font-bold">
          Themes
        </h2>
        <Link to="/themes" className="text-[13px] font-semibold text-accent hover:underline">
          Browse
        </Link>
      </div>
      <div className="flex gap-2">
        {themes.map((item) => (
          <button
            key={item.slug}
            onClick={() => preview({ slug: item.slug, name: item.name, tokens: item.tokens })}
            title={`Preview ${item.name}`}
            aria-label={`Preview ${item.name}`}
            className={`flex h-9 flex-1 overflow-hidden rounded-md border-2 transition-transform hover:-translate-y-0.5 ${
              theme?.slug === item.slug ? "border-accent" : "border-line"
            }`}
          >
            <span className="w-1/3" style={{ background: item.tokens.light.rail }} />
            <span className="w-1/3" style={{ background: item.tokens.light.ground }} />
            <span className="w-1/3" style={{ background: item.tokens.light.money }} />
          </button>
        ))}
      </div>
      <p className="text-[13px] leading-snug text-muted">
        Design a theme and sell it in the store.{" "}
        <Link to="/themes/new" className="font-semibold text-accent hover:underline">
          Make one
        </Link>
      </p>
    </section>
  );
}
