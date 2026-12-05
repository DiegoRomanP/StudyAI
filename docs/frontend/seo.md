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
| `/` | `index.html` (y `LandingPage`) | StudyInFlow · Planificador de estudio con IA | Sí |
| `/terminos`, `/privacidad`, `/contacto` | `PublicLayout` (descripción por `pathname`) | `<título> \| StudyInFlow` | Sí, canonical propio |
| `/registro` | `AuthLayout` | Crea tu cuenta gratis \| StudyInFlow | No |
| `/login`, `/recuperar`, `/restablecer` | `AuthLayout` | `<título> \| StudyInFlow` | No |
| Rutas de la app | `AppShell` (`pageTitle`) | `<sección> \| StudyInFlow` | No |
| 404 | `NotFoundPage` | Página no encontrada \| StudyInFlow | No |

Los textos deben ser veraces: app gratuita, 10 créditos gratis de IA al registrarse, API key propia opcional
(5 proveedores), solo mayores de 18, sin compras. Test: `src/__tests__/pageMeta.test.tsx`.

## JSON-LD

Un único `<script type="application/ld+json">` en `index.html` con `@graph`: `Organization`, `WebSite` y
`WebApplication` (`isAccessibleForFree`, `offers.price` `0`, `audience.suggestedMinAge` 18). Prohibido añadir
precios distintos de 0, `aggregateRating` o reseñas. La CSP (`script-src 'self'`) no lo bloquea: es un bloque
de datos, no se ejecuta.

## Redirecciones (`public/_redirects`)

`/precios` → `/` y `/reclamaciones` → `/contacto` con 301, **antes** del comodín `/* /index.html 200`.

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
