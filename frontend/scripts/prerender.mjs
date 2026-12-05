import { readFile, rm, writeFile } from "node:fs/promises";

const dist = new URL("../dist/", import.meta.url);
const ssr = new URL("../.ssr/", import.meta.url);

const { prerender } = await import(new URL("entry-server.js", ssr).href);
const files = await prerender(await readFile(new URL("index.html", dist), "utf8"));
for (const [name, html] of Object.entries(files)) await writeFile(new URL(name, dist), html);
await rm(ssr, { recursive: true, force: true });
console.log(`prerendered: ${Object.keys(files).join(", ")}`);
