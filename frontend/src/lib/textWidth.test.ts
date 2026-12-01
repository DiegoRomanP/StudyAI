import { describe, expect, it } from "vitest";

import { textWidth } from "./textWidth";

describe("textWidth", () => {
  it("scales linearly with fontSize and defaults to 16px", () => {
    expect(textWidth("Hola")).toBeCloseTo(textWidth("Hola", 16));
    expect(textWidth("Hola", 12)).toBeCloseTo(textWidth("Hola", 16) * 0.75);
  });

  it("accounts for narrow, wide, digit and CJK glyphs", () => {
    expect(textWidth("iii", 16)).toBeLessThan(textWidth("WWW", 16));
    expect(textWidth("123", 16)).toBeGreaterThan(textWidth("abc", 16));
    expect(textWidth("水", 16)).toBe(20);
  });
});
