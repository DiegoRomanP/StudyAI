import { useQuery } from "@tanstack/react-query";

import { api } from "../api/endpoints";

export const ACCOUNT_USAGE_QUERY_KEY = ["account-usage"] as const;

export function useAccountUsage(enabled = true) {
  return useQuery({ queryKey: ACCOUNT_USAGE_QUERY_KEY, queryFn: api.getAccountUsage, enabled });
}
