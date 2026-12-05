import { Writable } from "node:stream";
import type { ReactNode } from "react";
import { renderToPipeableStream } from "react-dom/server";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { domAnimation, LazyMotion, MotionConfig } from "motion/react";
import { StaticRouter } from "react-router-dom/server";

import App from "./App";
import { serverPageMeta, SITE_URL, type PageMeta } from "./lib/pageMeta";
import { NotFoundPage } from "./pages/NotFoundPage";

export const PRERENDERED_ROUTES = ["/", "/terminos", "/privacidad", "/contacto", "/demo"];

function escapeHtml(value: string) {
  return value.replace(/&/g, "&amp;").replace(/"/g, "&quot;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
}

function toHtml(node: ReactNode) {
  return new Promise<string>((resolve, reject) => {
    let html = "";
    const sink = new Writable({
      write(chunk, _encoding, done) {
        html += chunk;
        done();
      },
      final(done) {
        resolve(html);
        done();
      },
    });
    const { pipe } = renderToPipeableStream(node, {
      onAllReady: () => pipe(sink),
      onShellError: reject,
      onError: reject,
    });
  });
}

async function renderRoute(url: string, page: ReactNode) {
  serverPageMeta.current = undefined;
  const body = await toHtml(
    <QueryClientProvider client={new QueryClient()}>
      <MotionConfig reducedMotion="user">
        <LazyMotion features={domAnimation} strict>
          <StaticRouter location={url}>{page}</StaticRouter>
        </LazyMotion>
      </MotionConfig>
    </QueryClientProvider>,
  );
  if (!serverPageMeta.current) throw new Error(`${url} does not call usePageMeta`);
  return { body, meta: serverPageMeta.current };
}

export function applyHead(template: string, { title, description, path, noindex }: PageMeta, body = "") {
  const set = (html: string, pattern: RegExp, value: string) =>
    html.replace(pattern, (_match, start: string) => start + escapeHtml(value));
  let html = template.replace(/<title>[^<]*<\/title>/, () => `<title>${escapeHtml(title)}</title>`);
  html = set(html, /(<meta\s+property="og:title"\s+content=")[^"]*/, title);
  if (description) {
    html = set(html, /(<meta\s+name="description"\s+content=")[^"]*/, description);
    html = set(html, /(<meta\s+property="og:description"\s+content=")[^"]*/, description);
  }
  if (path === undefined) {
    html = html.replace(/\s*<link rel="canonical"[^>]*>/, "").replace(/\s*<meta property="og:url"[^>]*>/, "");
  } else {
    html = set(html, /(<link rel="canonical" href=")[^"]*/, SITE_URL + path);
    html = set(html, /(<meta property="og:url" content=")[^"]*/, SITE_URL + path);
  }
  if (noindex) html = html.replace("</head>", () => '  <meta name="robots" content="noindex, nofollow" />\n  </head>');
  return html.replace('<div id="root"></div>', () => `<div id="root">${body}</div>`);
}

export async function prerender(template: string) {
  const files: Record<string, string> = {
    "spa.html": applyHead(template, { title: "StudyInFlow", noindex: true }),
  };
  for (const url of PRERENDERED_ROUTES) {
    const { body, meta } = await renderRoute(url, <App />);
    files[url === "/" ? "index.html" : `${url.slice(1)}.html`] = applyHead(template, meta, body);
  }
  const notFound = await renderRoute(
    "/404",
    <main className="mx-auto max-w-2xl px-4 py-16">
      <NotFoundPage />
    </main>,
  );
  files["404.html"] = applyHead(template, notFound.meta, notFound.body);
  return files;
}
