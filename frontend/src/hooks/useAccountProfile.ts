import { useQuery } from "@tanstack/react-query";

import { api } from "../api/endpoints";
import { useAppConfig } from "./useAppConfig";
import { useAuth } from "./useAuth";

export const ACCOUNT_PROFILE_QUERY_KEY = ["account-me"] as const;

export function useAccountProfile() {
  const { hasLogin } = useAppConfig();
  const { session } = useAuth();
  const enabled = hasLogin && Boolean(session);
  const query = useQuery({
    queryKey: ACCOUNT_PROFILE_QUERY_KEY,
    queryFn: api.getAccountMe,
    enabled,
    retry: false,
    staleTime: 5 * 60 * 1000,
  });

  return {
    ...query,
    enabled,
    isAdmin: query.data?.is_admin === true,
  };
}
