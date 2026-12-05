import { UserRound } from "lucide-react";

import { AsyncState } from "../components/AsyncState";
import { CreditNotice } from "../components/credits/CreditNotice";
import { Card, PageHeader, Skeleton } from "../components/ui";
import { useAccountUsage } from "../hooks/useAccountUsage";

const formatUsage = (used: number, max: number | null) => (max === null ? `${used} (sin límite)` : `${used} de ${max}`);

export function AccountPage() {
  const usage = useAccountUsage();

  return (
    <section className="max-w-3xl space-y-6">
      <PageHeader icon={UserRound} title="Cuenta" />
      <CreditNotice />
      <Card className="space-y-3">
        <h2 className="font-display text-lg font-bold text-text-primary">Límites de uso</h2>
        <AsyncState
          data={usage.data}
          isLoading={usage.isPending}
          isError={usage.isError}
          isFetching={usage.isFetching}
          onRetry={() => void usage.refetch()}
          loadingLabel="Cargando límites de uso"
          loading={<Skeleton height={64} />}
          empty={null}
          initialErrorMessage="No se pudieron cargar tus límites de uso."
        >
          {(data) => (
            <dl className="divide-y divide-line text-sm">
              {[
                { label: "Documentos", value: formatUsage(data.documents_used, data.max_documents) },
                { label: "Metas activas", value: formatUsage(data.active_goals_used, data.max_active_goals) },
              ].map((row) => (
                <div key={row.label} className="flex justify-between gap-3 py-3">
                  <dt className="text-text-muted">{row.label}</dt>
                  <dd className="font-semibold text-text-primary">{row.value}</dd>
                </div>
              ))}
            </dl>
          )}
        </AsyncState>
      </Card>
    </section>
  );
}
