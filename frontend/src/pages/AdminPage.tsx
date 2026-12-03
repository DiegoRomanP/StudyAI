import { ShieldCheck } from "lucide-react";
import { useState } from "react";

import type { AdminUserRowDTO } from "../api/types";
import { AdminCreditAdjustDialog } from "../components/admin/AdminCreditAdjustDialog";
import { AdminOverviewCards, type AdminPeriodDays } from "../components/admin/AdminOverviewCards";
import { AdminUsersTable } from "../components/admin/AdminUsersTable";
import { PageHeader } from "../components/ui";
import { useAdminOverview, useAdminUserDetail, useAdminUsers } from "../hooks/useAdmin";

const USERS_PAGE_SIZE = 50;

export function AdminPage() {
  const [days, setDays] = useState<AdminPeriodDays>("30");
  const [search, setSearch] = useState("");
  const [offset, setOffset] = useState(0);
  const [selectedUserId, setSelectedUserId] = useState<number | null>(null);
  const [adjustUser, setAdjustUser] = useState<AdminUserRowDTO | null>(null);

  const overviewQuery = useAdminOverview(Number(days));
  const usersQuery = useAdminUsers(search.trim(), USERS_PAGE_SIZE, offset);
  const userDetailQuery = useAdminUserDetail(selectedUserId);

  function handleSearchChange(nextSearch: string) {
    setSearch(nextSearch);
    setOffset(0);
  }

  return (
    <div className="space-y-8">
      <PageHeader icon={ShieldCheck} title="Administración" />

      <AdminOverviewCards
        days={days}
        onDaysChange={setDays}
        overview={overviewQuery.data}
        isLoading={overviewQuery.isPending}
        isError={overviewQuery.isError}
        isFetching={overviewQuery.isFetching}
        onRetry={() => void overviewQuery.refetch()}
      />

      <AdminUsersTable
        search={search}
        onSearchChange={handleSearchChange}
        limit={USERS_PAGE_SIZE}
        offset={offset}
        onPageChange={setOffset}
        usersPage={usersQuery.data}
        isLoading={usersQuery.isPending}
        isError={usersQuery.isError}
        isFetching={usersQuery.isFetching}
        onRetry={() => void usersQuery.refetch()}
        selectedUserId={selectedUserId}
        onSelectUser={setSelectedUserId}
        userDetail={userDetailQuery.data}
        isDetailLoading={userDetailQuery.isPending}
        isDetailError={userDetailQuery.isError}
        onRetryDetail={() => void userDetailQuery.refetch()}
        onOpenAdjust={setAdjustUser}
      />

      <AdminCreditAdjustDialog
        user={adjustUser}
        open={adjustUser !== null}
        onClose={() => setAdjustUser(null)}
      />
    </div>
  );
}
