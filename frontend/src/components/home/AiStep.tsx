import { useState } from "react";
import { Check, ExternalLink, TriangleAlert } from "lucide-react";
import { Link } from "react-router-dom";

import { getApiErrorMessage } from "../../api/errors";
import type { FreeAiDTO, ProviderCatalogEntry } from "../../api/types";
import {
  useDeactivateAllLlmCredentials,
  useLlmCredentials,
  useLlmRuntime,
  useProviderCatalog,
} from "../../hooks/queries";
import { useDemoAccepted } from "../../hooks/useDemoAccepted";
import { useAppConfig } from "../../hooks/useAppConfig";
import { useCredits } from "../../hooks/useCredits";
import { KEY_SOURCES, KEY_STEPS } from "../../lib/aiSetupHelp";
import { CreditNotice } from "../credits/CreditNotice";
import { getConfirmedRuntimeProvider, resolveLlmRuntime } from "../llm/LlmRuntimeSummary";
import { ProviderSetup } from "../llm/ProviderSetup";
import { Alert, Button, SegmentedControl, Spinner } from "../ui";

export type AiReadiness =
  | { status: "pending" }
  | { status: "unknown" }
  /** Nothing usable yet; `freeLimit` is set when the included AI ran out for today. */
  | { status: "needs-setup"; freeLimit?: number; unavailable?: boolean }
  | { status: "ready"; title: string; detail: string; bundled: boolean };

/** Today's allowance of the included AI, if the server sent a well-formed one. */
export function readFreeAi(runtime: unknown): FreeAiDTO | null {
  const value = (runtime as { free_ai?: unknown } | null | undefined)?.free_ai;
  if (typeof value !== "object" || value === null) return null;
  const { limit, used, remaining } = value as Record<string, unknown>;
  return typeof limit === "number" && typeof used === "number" && typeof remaining === "number"
    ? { limit, used, remaining }
    : null;
}

/**
 * Whether the AI step is complete. A real provider (the learner's key or the
 * included free AI while it has uses left) counts; the demo mode counts only after the learner
 * chose it on purpose, so nobody lands on example content without knowing it.
 */
export function useAiReadiness(): AiReadiness {
  const catalogQuery = useProviderCatalog();
  const runtimeQuery = useLlmRuntime();
  const { accepted: demoAccepted } = useDemoAccepted();
  const { isSaas } = useAppConfig();

  if (runtimeQuery.isPending || catalogQuery.isPending) return { status: "pending" };
  if (runtimeQuery.error || catalogQuery.error) return { status: "unknown" };
  const resolved = resolveLlmRuntime(runtimeQuery.data, catalogQuery.data);
  if (resolved.kind === "unknown") return { status: "unknown" };
  if (resolved.kind === "unavailable") return { status: "needs-setup", unavailable: true };
  if (resolved.kind === "mock") {
    return demoAccepted
      ? {
          status: "ready",
          title: "Modo demo",
          detail: "Contenido de ejemplo, sin IA real.",
          bundled: false,
        }
      : { status: "needs-setup" };
  }
  if (resolved.kind === "env" && resolved.bundled) {
    if (isSaas) {
      return { status: "ready", title: "IA incluida", detail: "Cada plan gasta 1 crédito.", bundled: true };
    }
    const free = readFreeAi(runtimeQuery.data);
    if (free && free.remaining === 0) return { status: "needs-setup", freeLimit: free.limit };
    return {
      status: "ready",
      title: "IA gratuita",
      detail: free ? `Te quedan ${free.remaining} de ${free.limit} usos hoy.` : "Gratis, con uso limitado.",
      bundled: true,
    };
  }
  return {
    status: "ready",
    title: resolved.kind === "env" ? `Usando ${resolved.label} del servidor` : `Usando ${resolved.label}`,
    detail: `Modelo: ${resolved.model}`,
    bundled: false,
  };
}

type Path = "free" | "key";

/**
 * Step "Elige tu IA" of the setup wizard: the included AI (saas credits, or self-hosted with a few uses per
 * day) or the learner's own API key. In demo mode, continuing without AI is the last resort.
 * The save → test → activate flow of a key is the same as in Conectar IA.
 */
export function AiStep() {
  const catalogQuery = useProviderCatalog();
  const credentialsQuery = useLlmCredentials();
  const runtimeQuery = useLlmRuntime();
  const readiness = useAiReadiness();
  const { isSaas } = useAppConfig();
  const { accept: acceptDemo } = useDemoAccepted();
  const useFree = useDeactivateAllLlmCredentials();
  const { outOfCredits } = useCredits();
  const [chosenPath, setChosenPath] = useState<Path | null>(null);
  const [selectedProvider, setSelectedProvider] = useState<ProviderCatalogEntry["provider"] | null>(null);

  const catalog = catalogQuery.data;
  const runtimeRefreshing = runtimeQuery.isPending || runtimeQuery.isFetching || catalogQuery.isPending;
  const confirmedProvider = getConfirmedRuntimeProvider(runtimeQuery.data, catalog, {
    isRefreshing: runtimeRefreshing,
    error: runtimeQuery.error ?? catalogQuery.error,
  });
  const resolved = resolveLlmRuntime(runtimeQuery.data, catalog);
  const freeAi = isSaas ? null : readFreeAi(runtimeQuery.data);
  const freeActive = resolved.kind === "env" && resolved.bundled;
  const usingOwn = resolved.kind === "user";
  const included = isSaas && freeActive;
  const activePath: Path | null = freeActive ? "free" : usingOwn ? "key" : null;
  const path: Path = chosenPath ?? (included || (freeAi && !usingOwn) ? "free" : "key");

  const providerKey = selectedProvider ?? (resolved.kind === "user" ? resolved.provider : null);
  const selectedEntry = catalog?.find((entry) => entry.provider === providerKey);

  function credentialFor(entry: ProviderCatalogEntry) {
    return credentialsQuery.data?.find((item) => item.provider === entry.provider);
  }

  if (readiness.status === "pending") {
    return <Spinner label="Consultando el proveedor de IA…" />;
  }

  // Can't confirm the current AI: let the learner retry *or* pick another provider below.
  const unknownBanner = readiness.status === "unknown" && (
    <div className="flex flex-col items-start gap-2 text-sm text-state-warning sm:flex-row sm:items-center">
      <span className="inline-flex items-center gap-2">
        <TriangleAlert aria-hidden="true" className="h-4 w-4" />
        No pudimos comprobar tu IA.
      </span>
      <Button
        type="button"
        variant="secondary"
        onClick={() => {
          void catalogQuery.refetch();
          void runtimeQuery.refetch();
        }}
      >
        Reintentar
      </Button>
      <span className="text-text-muted">O elige otra IA aquí abajo.</span>
    </div>
  );

  const inUse = (value: Path) => (activePath === value && readiness.status === "ready" ? " (en uso)" : "");
  const options: { value: Path; label: string }[] = [
    ...(freeAi ? [{ value: "free" as const, label: `Gratis · ${freeAi.limit} al día${inUse("free")}` }] : []),
    ...(included ? [{ value: "free" as const, label: `IA incluida${inUse("free")}` }] : []),
    { value: "key", label: `Mi API key${included ? " (opcional)" : inUse("key")}` },
  ];

  return (
    <div className="space-y-4">
      {unknownBanner}
      {resolved.kind === "unavailable" && !outOfCredits && (
        <p className="text-sm text-state-warning">{resolved.detail}</p>
      )}
      <CreditNotice />
      {readiness.status === "ready" && !readiness.bundled && (
        <p aria-live="polite" className="text-sm text-text-muted">
          <span className="font-medium text-text-primary">{readiness.title}</span> · {readiness.detail}
        </p>
      )}
      <SegmentedControl appearance="chips" label="Cómo usar la IA" value={path} onChange={setChosenPath} options={options} />

      {path === "free" && included && (
        <p className="text-sm text-text-primary">
          No necesitas conectar nada: puedes continuar con la IA incluida. Tu propia API key es opcional.
        </p>
      )}

      {path === "free" && freeAi && (
        <div className="space-y-3 rounded-surface border border-line bg-surface-subtle/50 p-3">
          <p className="text-sm text-text-primary">
            {freeAi.remaining > 0
              ? `Cada plan o refuerzo con IA gasta 1 uso. Te quedan ${freeAi.remaining} de ${freeAi.limit} hoy.`
              : `Hoy ya usaste tus ${freeAi.limit} usos. Vuelve mañana o usa tu API key.`}
          </p>
          {freeActive && freeAi.remaining > 0 ? (
            <p className="inline-flex items-center gap-1.5 text-sm font-medium text-state-success">
              <Check aria-hidden="true" className="h-4 w-4" strokeWidth={2.5} />
              En uso
            </p>
          ) : (
            !freeActive && (
              <Button
                type="button"
                onClick={() => useFree.mutate()}
                disabled={useFree.isPending || freeAi.remaining === 0}
              >
                {useFree.isPending ? "Cambiando…" : "Usar la IA gratuita"}
              </Button>
            )
          )}
          {useFree.isError && (
            <Alert tone="error" title="No se pudo cambiar a la IA gratuita">
              <p>{getApiErrorMessage(useFree.error, "Inténtalo de nuevo.")}</p>
            </Alert>
          )}
        </div>
      )}

      {path === "key" && (
        <div className="space-y-3 rounded-surface border border-line bg-surface-subtle/50 p-3">
          <SegmentedControl
            appearance="chips"
            label="Proveedores disponibles"
            value={providerKey ?? ""}
            onChange={(value) => setSelectedProvider(value === "" ? null : (value as ProviderCatalogEntry["provider"]))}
            options={(catalog ?? []).map((entry) => ({
              value: entry.provider as string,
              label: confirmedProvider === entry.provider ? `${entry.label} (activo)` : entry.label,
            }))}
          />
          {selectedEntry ? (
            <ProviderSetup
              key={selectedEntry.provider}
              catalogEntry={selectedEntry}
              credential={credentialFor(selectedEntry)}
              isRuntimeActive={confirmedProvider === selectedEntry.provider}
              refreshCredentials={credentialsQuery.refetch}
              variant="compact"
            />
          ) : null}
          <details className="text-sm">
            <summary className="inline-flex min-h-11 cursor-pointer items-center font-medium text-action hover:underline">
              ¿Cómo conseguir una API key?
            </summary>
            <div className="space-y-3 pb-1 pt-2">
              <ol className="list-decimal space-y-1 pl-5 text-text-primary">
                {KEY_STEPS.map((step) => (
                  <li key={step}>{step}</li>
                ))}
              </ol>
              <ul aria-label="Dónde conseguir una API key" className="space-y-1">
                {KEY_SOURCES.map((source) => {
                  const label = catalog?.find((entry) => entry.provider === source.provider)?.label ?? source.provider;
                  return (
                    <li key={source.provider} className="flex flex-wrap items-center gap-x-3 gap-y-1">
                      <a
                        href={source.url}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="inline-flex min-h-11 items-center gap-1.5 font-medium text-action hover:underline"
                      >
                        {label}
                        <ExternalLink aria-hidden="true" className="h-3.5 w-3.5" />
                        <span className="sr-only">(se abre en otra pestaña)</span>
                      </a>
                      <span className="text-text-muted">{source.note}</span>
                    </li>
                  );
                })}
              </ul>
            </div>
          </details>
          <Link to="/settings" className="inline-flex min-h-11 items-center text-sm text-action hover:underline">
            Más opciones
          </Link>
        </div>
      )}

      {readiness.status === "needs-setup" && resolved.kind === "mock" && (
        <div className="flex flex-wrap items-center gap-x-3 gap-y-1 border-t border-line pt-3 text-sm text-text-muted">
          <span>¿Solo probar?</span>
          <Button type="button" variant="ghost" className="!min-h-10" onClick={acceptDemo}>
            Seguir en modo demo
          </Button>
          <span className="basis-full text-xs">Contenido de ejemplo, sin IA real.</span>
        </div>
      )}
    </div>
  );
}
