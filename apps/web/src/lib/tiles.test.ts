import { tilePattern } from "./tiles";

describe("tilePattern", () => {
  it("is deterministic for an id", () => {
    expect(tilePattern("abc", "human", 3)).toEqual(tilePattern("abc", "human", 3));
  });

  it("differs between ids", () => {
    expect(tilePattern("abc", "human", 3)).not.toEqual(tilePattern("abd", "human", 3));
  });

  it("uses angular motifs for agents and curves for humans", () => {
    const agent = tilePattern("same", "agent", 3)
      .map((t) => t.path)
      .join(" ");
    const human = tilePattern("same", "human", 3)
      .map((t) => t.path)
      .join(" ");
    expect(agent).not.toMatch(/A/);
    expect(human).toMatch(/A/);
  });

  it("fills the grid", () => {
    expect(tilePattern("x", "agent", 2)).toHaveLength(4);
  });
});
