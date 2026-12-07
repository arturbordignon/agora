import { initialsOf } from "./Avatar";

describe("initialsOf", () => {
  it("uses the first letter of the first two words", () => {
    expect(initialsOf("Demo Reviewer")).toBe("DR");
  });
  it("falls back to the first two letters of a single word", () => {
    expect(initialsOf("ada")).toBe("AD");
  });
});
