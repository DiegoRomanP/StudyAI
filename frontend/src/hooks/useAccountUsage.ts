import { useQuery } from "@tanstack/react-query";

import { api } from "../api/endpoints";

export function useAccountUsage() {
  return useQuery({ queryKey: ["account-usage"], queryFn: api.getAccountUsage });
}
