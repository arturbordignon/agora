import { fontStack, themeStyle, type ThemeTokens } from "./theme";

const tokens: ThemeTokens = {
  light: { ground: "#ffffff", text_muted: "#4a5878" },
  dark: { ground: "#000000", text_muted: "#aaaaaa" },
  font_body: "serif",
  font_display: "unknown-font",
  radius: "sharp",
  density: "compact",
};

describe("themeStyle", () => {
  it("maps tokens to CSS variables", () => {
    const style = themeStyle(tokens, "dark");
    expect(style["--t-ground"]).toBe("#000000");
    expect(style["--t-text-muted"]).toBe("#aaaaaa");
    expect(style["--t-radius-sm"]).toBe("2px");
    expect(style["--t-space"]).toBe("0.8");
  });

  it("falls back to the system font for unknown keys", () => {
    expect(fontStack("unknown-font")).toBe(fontStack("system"));
    expect(themeStyle(tokens, "light")["--t-font-body"]).toContain("serif");
  });
});
