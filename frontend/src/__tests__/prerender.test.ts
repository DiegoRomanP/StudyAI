import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";

import { applyHead } from "../entry-server";

const template = readFileSync("index.html", "utf8");

describe("applyHead", () => {
  it("writes the page head and body into the template", () => {
    const html = applyHead(template, { title: "A & B | StudyInFlow", description: "Texto", path: "/terminos" }, "<h1>A</h1>");
    expect(html.match(/<title>/g)).toHaveLength(1);
    expect(html).toContain("<title>A &amp; B | StudyInFlow</title>");
    expect(html).toContain('<link rel="canonical" href="https://studyinflow.app/terminos" />');
    expect(html).toContain('<meta property="og:url" content="https://studyinflow.app/terminos" />');
    expect(html).toMatch(/name="description"\s+content="Texto"/);
    expect(html).toMatch(/property="og:description"\s+content="Texto"/);
    expect(html).toContain('<div id="root"><h1>A</h1></div>');
    expect(html).not.toContain('name="robots"');
  });

  it("drops canonical and adds noindex for pages without path", () => {
    const html = applyHead(template, { title: "404", noindex: true });
    expect(html).not.toContain('rel="canonical"');
    expect(html).not.toContain('property="og:url"');
    expect(html).toContain('<meta name="robots" content="noindex, nofollow" />');
  });
});
