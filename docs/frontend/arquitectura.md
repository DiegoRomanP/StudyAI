# Arquitectura frontend

> **Leer antes de** crear una página, ruta, hook o llamada a la API. Reglas obligatorias resumidas:
> `.claude/rules/frontend-ui.md`.

Vite + React 18 + TypeScript + Tailwind + TanStack Query + React Router + Axios.

## Capas

`src/pages/` (una por ruta) → `src/components/<dominio>/` → `src/hooks/` (TanStack Query: queries,
mutations, polling) → `src/api/` (frontera tipada de Axios). `apiClient` (`src/api/client.ts`) es la única
instancia de Axios (`VITE_API_URL`, default `http://localhost:8001`). Las páginas no llaman a Axios
directamente: usan un hook. Lógica pura en `src/lib/` (con tests).

## Rutas (`App.tsx`)

Públicas: `/` (landing), `/login`, `/registro`, `/recuperar`, `/restablecer` (ver «Capa de autenticación»), `/demo` (recorrido simulado con datos locales — **nunca importa el cliente de
API**), `/terminos`, `/privacidad`, `/contacto` (`/reclamaciones` ya no es ruta de la SPA: 301 a `/contacto` en `public/_redirects`) (marco `components/PublicLayout.tsx`; ver [funcionalidades/precios-pagos-y-legal.md](funcionalidades/precios-pagos-y-legal.md)). Dentro de `AppShell`: `/inicio` (home + asistente de configuración + coordinador «Estudiar»,
`useStudyStart`), `/plan`, `/plan/:planId`, `/session/:sessionId` (`?fase=test` abre el test; se renderiza
con `AppShell chrome="focus"`: solo `<main>`, sin navegación), `/practica` (práctica de solo lectura; nunca
escribe), `/temas` («Temas clave»), `/documents` («Recursos»), `/goals`, `/dashboard` («Estadísticas»),
`/preguntas` («Mis preguntas»), `/settings` («Conectar IA»), `/cuenta` (límites de uso) y `/admin` (carga perezosa `AdminPage` protegida por `RequireAdmin`; para usuarios no administradores o en modo demo pinta `NotFoundPage`).

## SEO estático y marca (`index.html` y `public/`)

- `frontend/index.html` declara de forma estática (sin depender de JS y compatible con la CSP actual) los metadatos de la marca **StudyInFlow**: `<title>` (`StudyInFlow · Planificador de estudio con IA`), `<meta name="description">`, `<link rel="canonical" href="https://studyinflow.app/">` y las etiquetas Open Graph (`og:title`, `og:description`, `og:url`, `og:type`, `og:site_name`, `og:locale`) y el JSON-LD; `usePageMeta` y el prerender los ajustan por ruta ([seo.md](seo.md)).
- `frontend/public/robots.txt` permite el rastreo (`Allow: /`) y declara `Sitemap: https://studyinflow.app/sitemap.xml`.
- `frontend/public/sitemap.xml` lista únicamente las rutas públicas indexables (`/`, `/demo`, `/terminos`, `/privacidad`, `/contacto`). **Regla:** `sitemap.xml` = solo rutas públicas (nunca `/login`, `/registro`, `/recuperar`, `/restablecer`, `/admin` ni rutas autenticadas).
- Las rutas públicas se prerenderizan en build (`src/entry-server.tsx`, `scripts/prerender.mjs`); las rutas solo cliente se reescriben a `/spa` en `public/_redirects` y lo demás responde `404.html`. Al añadir una ruta a `App.tsx`, añade su reescritura (lo exige `redirects.test.ts`). Detalle: [seo.md](seo.md).

## Capa de autenticación (Supabase)

Solo existe si `GET /config` dice `auth_mode: "supabase"` **y** hay `VITE_SUPABASE_URL` /
`VITE_SUPABASE_PUBLISHABLE_KEY` (nunca la clave secreta). Sin ellas `lib/supabase.ts` exporta `null` y la
app se comporta como siempre (demo / autoalojado): `RequireAuth` renderiza al instante y las páginas de login redirigen a `/inicio`.

- `lib/supabase.ts` (cliente o `null`), `hooks/useAuth.ts` (`session`, `user`, `loading`, `signOut`),
  `components/auth/RequireAuth.tsx` (envuelve `AppLayout`; sin sesión → `/login?next=…`) y
  `components/auth/AuthLayout.tsx` (marco de las páginas públicas `/login`, `/registro`, `/recuperar`,
  `/restablecer`). `lib/authErrors.ts`: mensajes en español y `safeNext` (solo rutas internas: rechaza `\` y caracteres de
  control, resuelve `next` con `new URL(next, origin)` y solo acepta el mismo origin; si no, `/inicio`).
- **T6**: el interceptor de `apiClient` pide `supabase.auth.getSession()` en **cada** petición y manda
  `Authorization: Bearer`; el token no se guarda en variables. Un 401 con `AUTH_REQUIRED` /
  `AUTH_INVALID_TOKEN` redirige a `/login?next=…`.
- **T7**: `signOut` y el cambio de `user.id` (o el evento `SIGNED_OUT`) ejecutan `queryClient.clear()`.
- El registro enlaza a `/terminos` y `/privacidad`. `/demo` sigue sin
  importar `api/client`. «Cerrar sesión» aparece en `AppShell` (`onSignOut`) solo con sesión.

## Convenciones que hay que reutilizar

| Necesitas | Usa |
|---|---|
| Parsear fechas del backend (UTC naive) | `parseApiDate` (`src/lib/studyProgress.ts`), nunca `new Date()` |
| Esperar un plan en PROCESSING | `usePlan` (polling cada 3 s con `refetchInterval`) |
| Lista larga «Tus …» | `useShowMore` (`src/hooks/useShowMore.ts`): corta a 6 con «Mostrar N más», en cliente (no hay paginación en backend); hoy en `DocumentsPage`/`GoalsPage`/`PlanPage` |
| Panel de confirmación / modal | `components/Dialog.tsx` |
| Estado vacío con CTA | `components/EmptyState.tsx` |
| Ayuda contextual | `PageHeader` (prop `help`), `HelpTip`, `HelpTerm`, `usePopover` (ver [funcionalidades/ayuda-y-onboarding.md](funcionalidades/ayuda-y-onboarding.md)) |
| Animar una entrada (ruta, fase, paso, superficie) | `useEnterAnimation` + presets (`components/motion/`); ver «Movimiento» en [diseno/sistema-visual.md](diseno/sistema-visual.md) |
| Carga / error de una query | `components/AsyncState.tsx` |
| Pintar Markdown del LLM | `SafeMarkdown` (ver [seguridad.md](seguridad.md)) |
| Barajar con orden estable | `seededShuffle` (`lib/shuffle.ts`) |
| Persistir algo por navegador | `localStorage` **siempre en try/catch** (patrón de `lib/onboardingStorage.ts`, `lib/quizDraft.ts`, `lib/reinforcePreference.ts`) |
| Modo de despliegue | `useAppConfig` (`GET /config`) |
| Perfil y rol admin | `hooks/useAccountProfile.ts` (`useAccountProfile`, clave `["account-me"]`, `enabled: hasLogin && Boolean(session)`, expone `isAdmin`); `AppShell` recibe `showAdmin` para mostrar «Administración» y resolver el título de `/admin` |
| Panel de administración | `hooks/useAdmin.ts` (`useAdminOverview`, `useAdminUsers`, `useAdminUserDetail`); sin créditos ni órdenes en la UI |
| Contacto | `hooks/useContact.ts` (`useSubmitComplaint`) |
| Apoyo y anuncios | `components/support/SupportLink` (`VITE_SUPPORT_URL` https) y `AdSlot` (`VITE_ADS_ENABLED`); nunca en modo Focus |
| Enlaces legales en pies | `LegalLinks` (`components/PublicLayout.tsx`): landing, páginas públicas y `AppShell` (prop `footer`) |
| Mensajes de error de la API | `src/api/errors.ts` (el 403 `PLAN_LIMIT_REACHED` se muestra con el `detail` del servidor vía `getApiErrorMessage`) |
| Tiempo relativo | `lib/timeAgo.ts` |

Un botón principal deshabilitado siempre muestra su motivo visible enlazado con `aria-describedby`.

## Carga

- **Esqueleto con la forma del contenido**, nunca spinner de página completa: cada página pasa a `AsyncState` (`loading`) o pinta directamente `Skeleton` con la geometría real (filas de plan/meta/documento, rejilla de temas, 4 tiles + bloque del dashboard, proveedores). El fallback de `Suspense` en `App.tsx` es `components/PageSkeleton.tsx`.
- **Carga diferida (`lazy`)**: el chunk de entrada solo lleva la portada, las legales, login/registro y la 404. Todas las páginas de `AppShell` y `/demo` son `lazy` (las de `AppShell` comparten el `Suspense` del `Outlet` en `AppLayout`). Markdown (react-markdown + KaTeX, `SafeMarkdown`) y Recharts quedan fuera del chunk de entrada. Medido con `npm run build` (2026-12-05): `index-*.js` 575,05 kB (183,62 kB gzip) → 459,55 kB (149,66 kB gzip), −20 % raw / −18,5 % gzip. Una página nueva de la app se añade como `lazy`; sus tests usan `findBy*`.
- Los textos de carga siguen en un contenedor `role="status"` con su nombre (`loadingLabel`, «Cargando plan…», «Cargando proveedores…»…): los tests y lectores de pantalla dependen de ellos.
- `Skeleton` lleva `skeleton-delay` (aparece tras 150 ms: sin destello en cargas rápidas).
- `AsyncState` anima el contenedor con `useEnterAnimation(ref, "content", hasData, { skipFirst: true })`: solo en «cargando → datos», no en refetch ni con caché.
- «Actualizando datos…» es una píldora `absolute` arriba a la derecha (`pointer-events-none`): refrescar no empuja el contenido.
- Usa `isPending` (no `isLoading`) para decidir «cargando»: sin red la query queda pausada y `isLoading` sería `false`, lo que mostraría un vacío falso (patrón de `PlanPage`, aplicado también a `DocumentsPage` y `SettingsPage`).
