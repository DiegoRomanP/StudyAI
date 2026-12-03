import { describe, expect, it } from "vitest";

import { safeNext } from "./authErrors";

describe("safeNext", () => {
  it.each(["/\\evil.com", "//evil.com", "javascript:alert(1)", "https://evil.com", "/\t/evil.com", null, ""])(
    "rejects %s",
    (next) => {
      expect(safeNext(next)).toBe("/inicio");
    },
  );

  it("keeps percent-encoded control characters inside the app origin", () => {
    expect(safeNext("/%09/evil.com")).toBe("/%09/evil.com");
  });

  it("keeps in-app path, query and hash", () => {
    expect(safeNext("/inicio?x=1#y")).toBe("/inicio?x=1#y");
  });
});
