import { CalendarDays, Coins, Cpu, CreditCard, Users } from "lucide-react";

import type { AdminOverviewDTO } from "../../api/types";
import { formatPrice } from "../../hooks/useBilling";
import { parseApiDate } from "../../lib/studyProgress";
import { AsyncState } from "../AsyncState";
import { Card, SegmentedControl, Skeleton, StatTile, type SegmentOption } from "../ui";

export type AdminPeriodDays = "7" | "30" | "90" | "0";

const PERIOD_OPTIONS: SegmentOption<AdminPeriodDays>[] = [
  { value: "7", label: "7d" },
  { value: "30", label: "30d" },
  { value: "90", label: "90d" },
  { value: "0", label: "Todo" },
];

function formatUsd(value: number) {
  return `$${value.toFixed(4)}`;
}

function formatDay(dateStr: string) {
  const date = parseApiDate(dateStr);
  if (!date) return dateStr;
  return date.toLocaleDateString("es-PE", { day: "2-digit", month: "short" });
}

function OverviewSkeleton() {
  return (
    <div className="space-y-4">
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
        {Array.from({ length: 5 }).map((_, index) => (
          <Skeleton key={index} height={104} />
        ))}
      </div>
      <Skeleton height={180} />
    </div>
  );
}

export function AdminOverviewCards({
  days,
  onDaysChange,
  overview,
  isLoading,
  isError,
  isFetching,
  onRetry,
}: {
  days: AdminPeriodDays;
  onDaysChange: (days: AdminPeriodDays) => void;
  overview: AdminOverviewDTO | undefined;
  isLoading: boolean;
  isError: boolean;
  isFetching: boolean;
  onRetry: () => void;
}) {
  return (
    <section aria-labelledby="admin-overview-heading" className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 id="admin-overview-heading" className="font-display text-xl font-semibold text-text-primary">
          Resumen operativo
        </h2>
        <SegmentedControl
          label="Período de métricas"
          options={PERIOD_OPTIONS}
          value={days}
          onChange={onDaysChange}
        />
      </div>

      <AsyncState
        data={overview}
        isLoading={isLoading}
        isError={isError}
        isFetching={isFetching}
        loading={<OverviewSkeleton />}
        loadingLabel="Cargando métricas de administración"
        empty={
          <Card>
            <p className="text-sm text-text-muted">Sin datos de métricas disponibles.</p>
          </Card>
        }
        onRetry={onRetry}
      >
        {(data) => {
          const totalCredits = data.credits.total_purchased_balance + data.credits.total_pass_balance;
          const totalTokens = data.llm_usage.input_tokens + data.llm_usage.output_tokens;
          const failurePercent = (data.plans.failure_rate * 100).toFixed(1);
          const adjustedText =
            data.credits.admin_adjusted_in_period >= 0
              ? `+${data.credits.admin_adjusted_in_period}`
              : `${data.credits.admin_adjusted_in_period}`;

          return (
            <div className="space-y-6">
              <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
                <StatTile
                  label="Usuarios"
                  value={data.users.total.toLocaleString("es-PE")}
                  hint={`${data.users.new} nuevos · ${data.users.verified} verificados · ${data.users.active_pass} pase activo · ${data.users.paid_users} de pago`}
                  icon={Users}
                />
                <StatTile
                  label="Planes"
                  value={data.plans.total.toLocaleString("es-PE")}
                  hint={`${data.plans.ready} listos · ${data.plans.processing} en proceso · ${data.plans.failed} fallidos (${failurePercent}% fallo)`}
                  icon={CalendarDays}
                  tone={data.plans.failure_rate > 0.1 ? "warning" : "flow"}
                />
                <StatTile
                  label="Consumo LLM"
                  value={formatUsd(data.llm_usage.cost_usd)}
                  hint={`${data.llm_usage.calls.toLocaleString("es-PE")} llamadas (${data.llm_usage.failed_calls} fallidas) · ${totalTokens.toLocaleString("es-PE")} tokens`}
                  icon={Cpu}
                />
                <StatTile
                  label="Créditos en circulación"
                  value={totalCredits.toLocaleString("es-PE")}
                  hint={`+${data.credits.granted_in_period} otorgados · -${data.credits.spent_in_period} gastados · ${adjustedText} ajuste`}
                  icon={Coins}
                />
                <StatTile
                  label="Órdenes y cobros"
                  value={formatPrice(data.orders.revenue_cents)}
                  hint={`${data.orders.paid_count} pagadas · ${data.orders.pending_count} pendientes · ${data.orders.failed_count} fallidas`}
                  icon={CreditCard}
                  tone="success"
                />
              </div>

              <p className="text-sm text-text-muted tabular-nums">
                Coste medio por plan: <span className="font-medium text-text-primary">{formatUsd(data.llm_usage.avg_cost_per_plan_usd)}</span>
                {" · "}Coste medio por refuerzo: <span className="font-medium text-text-primary">{formatUsd(data.llm_usage.avg_cost_per_reinforcement_usd)}</span>
                {" · "}Tokens en caché: <span className="font-medium text-text-primary">{data.llm_usage.cached_input_tokens.toLocaleString("es-PE")}</span>
              </p>

              <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
                <Card className="space-y-3">
                  <h3 className="font-display text-base font-semibold text-text-primary">
                    Desglose por modelo
                  </h3>
                  {data.llm_usage.by_model.length === 0 ? (
                    <p className="text-sm text-text-muted">Sin llamadas LLM registradas en el período.</p>
                  ) : (
                    <div className="overflow-x-auto">
                      <table className="w-full text-left text-sm tabular-nums">
                        <thead className="border-b border-line text-xs text-text-muted">
                          <tr>
                            <th className="py-2 pr-3 font-medium">Modelo</th>
                            <th className="py-2 pr-3 font-medium">Llamadas</th>
                            <th className="py-2 pr-3 font-medium">Tokens</th>
                            <th className="py-2 font-medium text-right">Coste USD</th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-line">
                          {data.llm_usage.by_model.map((row) => (
                            <tr key={`${row.provider}-${row.model}`}>
                              <td className="py-2 pr-3">
                                <span className="block font-medium text-text-primary">{row.model}</span>
                                <span className="text-xs text-text-muted">{row.provider}</span>
                              </td>
                              <td className="py-2 pr-3 text-text-primary">
                                {row.calls}
                                {row.failed_calls > 0 && (
                                  <span className="ml-1 text-xs text-state-error">
                                    ({row.failed_calls} err)
                                  </span>
                                )}
                              </td>
                              <td className="py-2 pr-3 text-text-muted">
                                {(row.input_tokens + row.output_tokens).toLocaleString("es-PE")}
                              </td>
                              <td className="py-2 text-right font-medium text-text-primary">
                                {formatUsd(row.cost_usd)}
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  )}
                </Card>

                <Card className="space-y-3">
                  <h3 className="font-display text-base font-semibold text-text-primary">
                    Serie diaria
                  </h3>
                  {data.llm_usage.daily.length === 0 ? (
                    <p className="text-sm text-text-muted">Sin actividad diaria registrada en el período.</p>
                  ) : (
                    <div className="overflow-x-auto">
                      <table className="w-full text-left text-sm tabular-nums">
                        <thead className="border-b border-line text-xs text-text-muted">
                          <tr>
                            <th className="py-2 pr-3 font-medium">Fecha</th>
                            <th className="py-2 pr-3 font-medium">Nuevos</th>
                            <th className="py-2 pr-3 font-medium">Planes</th>
                            <th className="py-2 pr-3 font-medium">Llamadas</th>
                            <th className="py-2 font-medium text-right">Coste USD</th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-line">
                          {data.llm_usage.daily.map((point) => (
                            <tr key={point.date}>
                              <td className="py-2 pr-3 text-text-primary">{formatDay(point.date)}</td>
                              <td className="py-2 pr-3 text-text-muted">{point.new_users}</td>
                              <td className="py-2 pr-3 text-text-muted">{point.plans_created}</td>
                              <td className="py-2 pr-3 text-text-primary">
                                {point.calls}
                                {point.failed_calls > 0 && (
                                  <span className="ml-1 text-xs text-state-error">
                                    ({point.failed_calls} err)
                                  </span>
                                )}
                              </td>
                              <td className="py-2 text-right font-medium text-text-primary">
                                {formatUsd(point.cost_usd)}
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  )}
                </Card>
              </div>
            </div>
          );
        }}
      </AsyncState>
    </section>
  );
}
