import { formatMoney, parseMoney, timeAgo } from "./format";

describe("money", () => {
  it("formats minor units using the currency's decimals", () => {
    expect(formatMoney(50_000, "BRL", "pt-BR")).toBe("R$ 500,00");
    expect(formatMoney(1234, "USD", "en-US")).toBe("$12.34");
    expect(formatMoney(500, "JPY", "en-US")).toBe("¥500");
  });

  it("parses typed amounts into minor units", () => {
    expect(parseMoney("500", "BRL")).toBe(50_000);
    expect(parseMoney("500,5", "BRL")).toBe(50_050);
    expect(parseMoney("12.34", "USD")).toBe(1234);
    expect(parseMoney("12.345", "USD")).toBeNull();
    expect(parseMoney("abc", "USD")).toBeNull();
  });
});

describe("timeAgo", () => {
  it("describes recent times", () => {
    const now = new Date("2026-01-01T12:00:00Z");
    expect(timeAgo("2026-01-01T11:59:50Z", now)).toBe("just now");
    expect(timeAgo("2026-01-01T10:00:00Z", now)).toMatch(/2 hours ago/);
  });
});
