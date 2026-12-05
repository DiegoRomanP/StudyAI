import { parseApiDate } from "../../lib/studyProgress";
import type {
  AdminUserDetailDTO,
  AdminUsersPageDTO,
  PlanStatus,
} from "../../api/types";
import { AsyncState } from "../AsyncState";
import { Badge, Button, Card, Input, Skeleton } from "../ui";

function formatShortDate(value: string | null) {
  const date = parseApiDate(value);
  if (!date) return "—";
  return date.toLocaleDateString("es-PE", {
    day: "2-digit",
    month: "short",
    year: "numeric",
  });
}

function planStatusBadge(status: PlanStatus) {
  if (status === "READY") return <Badge color="green">Listo</Badge>;
  if (status === "PROCESSING") return <Badge color="amber">En proceso</Badge>;
  return <Badge color="red">Fallido</Badge>;
}

function UsersTableSkeleton() {
  return (
    <div className="space-y-3">
      {Array.from({ length: 4 }).map((_, index) => (
        <Skeleton key={index} height={52} />
      ))}
    </div>
  );
}

export function AdminUsersTable({
  search,
  onSearchChange,
  limit,
  offset,
  onPageChange,
  usersPage,
  isLoading,
  isError,
  isFetching,
  onRetry,
  selectedUserId,
  onSelectUser,
  userDetail,
  isDetailLoading,
  isDetailError,
  onRetryDetail,
}: {
  search: string;
  onSearchChange: (value: string) => void;
  limit: number;
  offset: number;
  onPageChange: (nextOffset: number) => void;
  usersPage: AdminUsersPageDTO | undefined;
  isLoading: boolean;
  isError: boolean;
  isFetching: boolean;
  onRetry: () => void;
  selectedUserId: number | null;
  onSelectUser: (userId: number) => void;
  userDetail: AdminUserDetailDTO | undefined;
  isDetailLoading: boolean;
  isDetailError: boolean;
  onRetryDetail: () => void;
}) {
  return (
    <section aria-labelledby="admin-users-heading" className="space-y-4">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <h2 id="admin-users-heading" className="font-display text-xl font-semibold text-text-primary">
          Usuarios
        </h2>
        <div className="w-full sm:w-80">
          <Input
            id="admin-user-search"
            type="search"
            label="Buscar usuario"
            placeholder="Email o ID"
            value={search}
            onChange={(event) => onSearchChange(event.target.value)}
          />
        </div>
      </div>

      <AsyncState
        data={usersPage}
        isLoading={isLoading}
        isError={isError}
        isFetching={isFetching}
        isEmpty={(page) => page.items.length === 0}
        loading={<UsersTableSkeleton />}
        loadingLabel="Cargando usuarios"
        empty={
          <Card>
            <p className="text-sm text-text-muted">
              No se encontraron usuarios{search.trim() ? ` para «${search.trim()}»` : ""}.
            </p>
          </Card>
        }
        onRetry={onRetry}
      >
        {(page) => {
          const rangeStart = page.total === 0 ? 0 : offset + 1;
          const rangeEnd = Math.min(offset + limit, page.total);
          const hasPrev = offset > 0;
          const hasNext = offset + limit < page.total;

          return (
            <Card className="space-y-4">
              <div className="overflow-x-auto">
                <table className="w-full text-left text-sm tabular-nums">
                  <thead className="border-b border-line text-xs text-text-muted">
                    <tr>
                      <th className="py-2 pr-3 font-medium">Usuario</th>
                      <th className="py-2 pr-3 font-medium">Estado</th>
                      <th className="py-2 pr-3 font-medium">Planes</th>
                      <th className="py-2 pr-3 font-medium">LLM USD</th>
                      <th className="py-2 font-medium text-right">Acciones</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-line">
                    {page.items.map((user) => {
                      const isSelected = selectedUserId === user.id;
                      return (
                        <tr
                          key={user.id}
                          className={isSelected ? "bg-action-subtle/50" : undefined}
                        >
                          <td className="py-3 pr-3">
                            <span className="block font-medium text-text-primary">{user.email}</span>
                            <span className="text-xs text-text-muted">
                              ID {user.id}
                            </span>
                          </td>
                          <td className="py-3 pr-3">
                            <div className="flex flex-wrap gap-1.5">
                              {user.email_verified_at ? (
                                <Badge color="green">Verificado</Badge>
                              ) : (
                                <Badge color="amber">Sin verificar</Badge>
                              )}
                              {user.is_admin && <Badge color="brand">Admin</Badge>}
                            </div>
                          </td>
                          <td className="py-3 pr-3">
                            <span className="text-text-primary">{user.plans_ready} listos</span>
                            {user.plans_failed > 0 && (
                              <span className="ml-2 inline-block">
                                <Badge color="red">{user.plans_failed} fallidos</Badge>
                              </span>
                            )}
                          </td>
                          <td className="py-3 pr-3 text-text-primary">
                            ${user.llm_cost_usd.toFixed(4)}
                          </td>
                          <td className="py-3 text-right">
                            <Button
                              type="button"
                              variant="secondary"
                              onClick={() => onSelectUser(user.id)}
                            >
                              Ver detalle
                            </Button>
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>

              <div className="flex flex-wrap items-center justify-between gap-3 border-t border-line pt-3">
                <p className="text-sm text-text-muted tabular-nums">
                  Mostrando {rangeStart}–{rangeEnd} de {page.total}
                </p>
                <div className="flex items-center gap-2">
                  <Button
                    type="button"
                    variant="secondary"
                    disabled={!hasPrev}
                    onClick={() => onPageChange(Math.max(0, offset - limit))}
                  >
                    Anterior
                  </Button>
                  <Button
                    type="button"
                    variant="secondary"
                    disabled={!hasNext}
                    onClick={() => onPageChange(offset + limit)}
                  >
                    Siguiente
                  </Button>
                </div>
              </div>
            </Card>
          );
        }}
      </AsyncState>

      {selectedUserId !== null && (
        <Card className="space-y-4" aria-labelledby="admin-user-detail-heading">
          <AsyncState
            data={userDetail}
            isLoading={isDetailLoading}
            isError={isDetailError}
            loading={<Skeleton height={160} />}
            loadingLabel="Cargando detalle del usuario"
            empty={<p className="text-sm text-text-muted">Sin detalle disponible.</p>}
            onRetry={onRetryDetail}
          >
            {(detail) => (
              <div className="space-y-5">
                <div className="space-y-1">
                  <h3
                    id="admin-user-detail-heading"
                    className="font-display text-lg font-semibold text-text-primary"
                  >
                    Detalle de {detail.user.email}
                  </h3>
                  <p className="text-sm text-text-muted tabular-nums">
                    ID {detail.user.id} · Alta {formatShortDate(detail.user.created_at)}
                  </p>
                </div>

                <p className="text-sm text-text-muted tabular-nums">
                  LLM total: <span className="font-medium text-text-primary">{detail.llm_totals.calls}</span> llamadas
                  {" ("}
                  {detail.llm_totals.failed_calls} fallidas{") · "}
                  {(detail.llm_totals.input_tokens + detail.llm_totals.output_tokens).toLocaleString("es-PE")} tokens
                  {" · "}
                  <span className="font-medium text-text-primary">
                    ${detail.llm_totals.cost_usd.toFixed(4)}
                  </span>
                </p>

                <div className="space-y-2">
                  <h4 className="text-sm font-semibold text-text-primary">Planes recientes</h4>
                  {detail.plans.length === 0 ? (
                    <p className="text-sm text-text-muted">Sin planes registrados.</p>
                  ) : (
                    <ul className="divide-y divide-line">
                      {detail.plans.map((plan) => (
                        <li key={plan.id} className="flex items-center justify-between gap-3 py-2 text-sm">
                          <div className="min-w-0">
                            <span className="block truncate font-medium text-text-primary">
                              {plan.title}
                            </span>
                            <span className="text-xs text-text-muted">
                              #{plan.id} · {formatShortDate(plan.created_at)}
                            </span>
                          </div>
                          {planStatusBadge(plan.status)}
                        </li>
                      ))}
                    </ul>
                  )}
                </div>
              </div>
            )}
          </AsyncState>
        </Card>
      )}
    </section>
  );
}
