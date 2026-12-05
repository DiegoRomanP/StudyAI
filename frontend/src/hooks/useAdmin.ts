import { keepPreviousData, useQuery } from "@tanstack/react-query";

import { api } from "../api/endpoints";

export const ADMIN_QUERY_KEY = ["admin"] as const;

export function useAdminOverview(days: number, enabled = true) {
  return useQuery({
    queryKey: [...ADMIN_QUERY_KEY, "overview", days],
    queryFn: () => api.getAdminOverview(days),
    enabled,
  });
}

export function useAdminUsers(q: string, limit: number, offset: number, enabled = true) {
  return useQuery({
    queryKey: [...ADMIN_QUERY_KEY, "users", q, limit, offset],
    queryFn: () => api.getAdminUsers(q, limit, offset),
    enabled,
    placeholderData: keepPreviousData,
  });
}

export function useAdminUserDetail(userId: number | null) {
  return useQuery({
    queryKey: [...ADMIN_QUERY_KEY, "user", userId],
    queryFn: () => api.getAdminUserDetail(userId as number),
    enabled: userId !== null,
  });
}
