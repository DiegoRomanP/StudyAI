import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api } from "../api/endpoints";
import type { AdminCreditAdjustRequest } from "../api/types";
import { CREDITS_QUERY_KEY } from "./useCredits";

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

export function useAdjustAdminCredits() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ userId, body }: { userId: number; body: AdminCreditAdjustRequest }) =>
      api.adjustAdminUserCredits(userId, body),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ADMIN_QUERY_KEY });
      void queryClient.invalidateQueries({ queryKey: CREDITS_QUERY_KEY });
    },
  });
}
