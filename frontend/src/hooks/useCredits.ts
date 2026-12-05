import { useAccountUsage } from "./useAccountUsage";
import { useAppConfig } from "./useAppConfig";
import { useLlmRuntime } from "./queries";

export function useCredits() {
  const config = useAppConfig();
  const usage = useAccountUsage(config.hasFreeCredits);
  const runtime = useLlmRuntime({ enabled: config.hasFreeCredits, retryOnMount: false });
  const total = config.hasFreeCredits ? usage.data?.total : undefined;
  const source = runtime.data?.source;
  return {
    total,
    source,
    outOfCredits: total === 0 && source === "UNAVAILABLE",
    isLoading: config.isPending || (config.hasFreeCredits && (usage.isLoading || runtime.isLoading)),
  };
}
