export function AdSlot() {
  if (import.meta.env.VITE_ADS_ENABLED !== "true") return null;
  return (
    <aside aria-label="Publicidad" className="mt-12 flex h-24 items-center justify-center overflow-hidden rounded-surface border border-line text-xs text-text-muted">
      Publicidad
    </aside>
  );
}
