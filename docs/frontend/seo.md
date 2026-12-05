# SEO técnico del frontend

> **Leer antes de** tocar `index.html`, `lib/pageMeta.ts`, `frontend/public/*` (`_headers`, `_redirects`,
> `sitemap.xml`, `robots.txt`, `llms.txt`, `fonts/`), los `@font-face` de `index.css` o el título de una página.

## Metadatos por ruta (`usePageMeta`)

`src/lib/pageMeta.ts` exporta `usePageMeta({ title, description?, path?, noindex? })`. Fija `document.title`
(título completo), `og:title`, y si se pasan: `meta[name=description]` + `og:description`, y
`link[rel=canonical]` + `og:url` (`https://studyinflow.app` + `path`). Sin `path` elimina canonical y `og:url`.
`noindex` pone `meta[name=robots]` = `noindex, nofollow`; si no, lo elimina. No uses `document.title` directo.

| Ruta | Dónde | Título | Indexable |
|---|---|---|---|
| `/` | `LandingPage` | StudyInFlow · Planificador de estudio con IA | Sí |
| `/terminos`, `/privacidad`, `/contacto` | `PublicLayout` (descripción por `pathname`) | `<título> \| StudyInFlow` | Sí, canonical propio |
| `/registro` | `AuthLayout` | Crea tu cuenta gratis \| StudyInFlow | No |
| `/login`, `/recuperar`, `/restablecer` | `AuthLayout` | `<título> \| StudyInFlow` | No |
| Rutas de la app | `AppShell` (`pageTitle`) | `<sección> \| StudyInFlow` | No |
| `/demo` | `DemoPage` | Demo del planificador de estudio con IA \| StudyInFlow | Sí, canonical propio |
| 404 | `NotFoundPage` | Página no encontrada \| StudyInFlow | No |

Los textos deben ser veraces: app gratuita, 10 créditos gratis de IA al registrarse, API key propia opcional
(5 proveedores), solo mayores de 18, sin compras. Test: `src/__tests__/pageMeta.test.tsx`.

## JSON-LD

Un único `<script type="application/ld+json">` en `index.html` con `@graph`: `Organization`, `WebSite` y
`WebApplication` (`isAccessibleForFree`, `offers.price` `0`, `audience.suggestedMinAge` 18). Prohibido añadir
precios distintos de 0, `aggregateRating` o reseñas. La CSP (`script-src 'self'`) no lo bloquea: es un bloque
de datos, no se ejecuta.

## Prerender en build (`entry-server.tsx`, `scripts/prerender.mjs`)

`npm run build` = `tsc` → `vite build` → `vite build --ssr src/entry-server.tsx --outDir .ssr` →
`node scripts/prerender.mjs` (borra `.ssr/`; nunca llega a `dist/`). `prerender()` renderiza con
`renderToPipeableStream` (`onAllReady`, así resuelve las rutas `lazy`) bajo `StaticRouter` y los mismos
providers que `main.tsx`, sin red. El `<head>` sale de `usePageMeta`: en SSR (`import.meta.env.SSR`) guarda
sus datos en `serverPageMeta` y `applyHead` reescribe `title`, `description`, `canonical`, `og:*` y `robots`.

| Archivo en `dist/` | Contenido |
|---|---|
| `index.html`, `terminos.html`, `privacidad.html`, `contacto.html`, `demo.html` | Rutas de `PRERENDERED_ROUTES` con HTML en `#root` |
| `404.html` | `NotFoundPage`, `noindex`, sin canonical |
| `spa.html` | Plantilla vacía con `noindex` para las rutas solo cliente |

Se escribe `ruta.html` y no `ruta/index.html` porque Cloudflare Pages sirve `x.html` en `/x` (200) y
`x/index.html` en `/x/` (redirige `/x` → `/x/`), lo que contradiría los canonical sin barra final.
`main.tsx` sigue con `createRoot` (sin hidratación): React sustituye el HTML prerenderizado al arrancar.
Para añadir una ruta pública indexable: añádela a `PRERENDERED_ROUTES` y a `sitemap.xml`.
Los `Reveal` y el hero salen con `style="opacity:0"` (estado inicial de Motion). Un `<noscript>` en `index.html` los
muestra sin JavaScript; con JavaScript la animación sigue igual. Una página sin `description` en `usePageMeta`
elimina la descripción de la anterior.

## Redirecciones y 404 (`public/_redirects`)

Primero los 301 `/precios` → `/` y `/reclamaciones` → `/contacto`; después una reescritura `200` a `/spa`
por cada ruta solo cliente de `App.tsx` (`/plan/*` y `/session/*` para las de parámetro). No hay comodín
`/*`: en Cloudflare Pages las reglas de `_redirects` se aplican **aunque exista el asset**, y con un
`404.html` en la raíz Pages desactiva el fallback SPA y responde 404 a lo que no existe.
`src/__tests__/redirects.test.ts` falla si una ruta de `App.tsx` (salvo `*` y las prerenderizadas) no tiene
reescritura. Ruta nueva en `App.tsx` → línea nueva en `_redirects`.

## Fuentes autoalojadas

Inter (400–700) y Manrope (500–800), subconjunto latin, OFL, como fuentes variables woff2 en
`public/fonts/` (`inter-latin-v20.woff2`, `manrope-latin-v23.woff2`). `@font-face` con `font-display: swap`
en `src/index.css` y `<link rel="preload" as="font" crossorigin>` en `index.html`. El nombre lleva la versión:
al cambiar el archivo, cambia el nombre (la caché es `immutable`). Sin Google Fonts: la CSP solo permite
`font-src 'self'`.

## Caché (`public/_headers`)

`/assets/*` (con hash de Vite) y `/fonts/*` (con versión): `Cache-Control: public, max-age=31536000, immutable`.
Las cabeceras de seguridad de `/*` se aplican a todo; no relajes la CSP.

## Rastreo

`sitemap.xml` lista solo rutas públicas indexables (actualiza `lastmod` al cambiarlas). `robots.txt` no
bloquea rutas privadas: se excluyen con `noindex`, que Google solo ve si puede rastrearlas. `llms.txt` resume
el producto para asistentes de IA con los mismos hechos veraces.
