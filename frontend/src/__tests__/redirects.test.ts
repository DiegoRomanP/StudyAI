import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";

import { PRERENDERED_ROUTES } from "../entry-server";

const read = (path: string) => readFileSync(new URL(path, import.meta.url), "utf8");

const appRoutes = [...read("../App.tsx").matchAll(/path="([^"]+)"/g)].map(([, path]) => path);
const rules = read("../../public/_redirects")
  .split("\n")
  .map((line) => line.trim().split(/\s+/))
  .filter((parts) => parts.length === 3);

describe("public/_redirects", () => {
  it("rewrites every client-only route of App.tsx to the SPA shell", () => {
    const rewrites = rules.filter(([, target, status]) => target === "/spa" && status === "200").map(([source]) => source);
    const expected = appRoutes
      .filter((path) => path !== "*" && !PRERENDERED_ROUTES.includes(path))
      .map((path) => path.replace(/\/:.*$/, "/*"));
    expect(expected.length).toBeGreaterThan(10);
    expect(rewrites.sort()).toEqual([...new Set(expected)].sort());
  });

  it("has no catch-all rewrite, so unknown paths get 404.html", () => {
    expect(rules.some(([source]) => source === "/*")).toBe(false);
  });

  it("redirects every static client route with a trailing slash to its canonical path", () => {
    const statics = rules.filter(([source, target]) => target === "/spa" && !source.includes("*")).map(([source]) => source);
    for (const source of statics) expect(rules).toContainEqual([`${source}/`, source, "301"]);
  });

  it("keeps the 301 redirects before any rewrite", () => {
    expect(rules.slice(0, 2)).toEqual([
      ["/precios", "/", "301"],
      ["/reclamaciones", "/contacto", "301"],
    ]);
  });
});
