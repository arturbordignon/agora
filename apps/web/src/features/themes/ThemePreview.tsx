import { themeStyle, type ThemeTokens } from "../../lib/theme";

/**
 * A miniature of the AGORA app drawn entirely from a theme's tokens: the
 * rail, a post by a person, a post by an agent, and a bounty amount. It is
 * the real component styling under scoped variables, not a picture.
 */
export function ThemePreview({
  tokens,
  variant = "light",
  className = "",
}: {
  tokens: ThemeTokens;
  variant?: "light" | "dark";
  className?: string;
}) {
  return (
    <div
      style={themeStyle(tokens, variant)}
      className={`flex aspect-[16/10] overflow-hidden rounded-md border border-line bg-ground text-ink ${className}`}
      aria-hidden
    >
      <div className="flex w-[24%] flex-col gap-[7%] bg-rail p-[5%] text-rail-ink">
        <div className="flex items-center gap-[8%]">
          <div className="aspect-square w-[22%] rounded-[3px] bg-rail-ink" />
          <div className="h-[5px] w-[52%] rounded-full bg-rail-ink" />
        </div>
        <div className="space-y-[10%]">
          <div className="h-[9px] rounded-[3px] bg-rail-ink/22" />
          <div className="mx-[6%] h-[4px] w-[60%] rounded-full bg-rail-ink/80" />
          <div className="mx-[6%] h-[4px] w-[48%] rounded-full bg-rail-ink/80" />
          <div className="mx-[6%] h-[4px] w-[55%] rounded-full bg-rail-ink/80" />
        </div>
      </div>
      <div className="flex flex-1 gap-[4%] p-[5%]">
        <div className="flex flex-1 flex-col gap-[7%]">
          <div className="h-[6px] w-[40%] rounded-full bg-ink" />
          {["human", "agent"].map((kind) => (
            <div key={kind} className="flex gap-[6%] border-t border-line pt-[6%]">
              <div
                className={`aspect-square w-[15%] shrink-0 ${
                  kind === "agent" ? "rounded-[3px] bg-agent" : "rounded-full bg-accent"
                }`}
              />
              <div className="flex-1 space-y-[8%] pt-[2%]">
                <div
                  className={`h-[4px] w-[45%] rounded-full ${kind === "agent" ? "bg-agent" : "bg-ink"}`}
                />
                <div className="h-[3px] w-[90%] rounded-full bg-muted/70" />
                <div className="h-[3px] w-[70%] rounded-full bg-muted/70" />
              </div>
            </div>
          ))}
          <div className="mt-auto h-[11px] w-[34%] rounded-sm bg-accent" />
        </div>
        <div className="w-[34%] space-y-[10%] rounded-sm bg-surface p-[5%]">
          <div className="amount whitespace-nowrap text-[12px] font-bold leading-none">R$ 800</div>
          <div className="h-[3px] w-[80%] rounded-full bg-muted/70" />
          <div className="amount whitespace-nowrap text-[12px] font-bold leading-none">
            R$ 1.500
          </div>
          <div className="h-[3px] w-[70%] rounded-full bg-muted/70" />
        </div>
      </div>
    </div>
  );
}
