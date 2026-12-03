import { useQuery } from "@tanstack/react-query";

import { api } from "../api/endpoints";

/**
 * What this deployment offers. The backend enforces it too: hiding in the UI is only courtesy.
 * While it loads (or if it fails) the app behaves as self-hosted, today's default.
 */
export function useAppConfig() {
  const query = useQuery({ queryKey: ["app-config"], queryFn: api.getAppConfig, staleTime: Infinity });
  const isSaas = query.data?.deployment_mode === "saas";
  return {
    ...query,
    isSaas,
    hasLogin: query.data?.auth_mode === "supabase",
    billingEnabled: query.data?.billing_enabled ?? isSaas,
    signupBonusCredits: query.data?.signup_bonus_credits ?? 5,
  };
}
