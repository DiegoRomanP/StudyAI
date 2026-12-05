import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

const api = vi.hoisted(() => ({
  getAppConfig: vi.fn(),
  getAccountUsage: vi.fn(),
  getLlmRuntime: vi.fn(),
  listProviderCatalog: vi.fn(),
  listLlmCredentials: vi.fn(),
  startReinforcement: vi.fn(),
}));

vi.mock("../api/endpoints", () => ({ api }));

import { getApiErrorMessage } from "../api/errors";
import type { SessionDetailDTO } from "../api/types";
import { CreditNotice } from "../components/credits/CreditNotice";
import { AiStep } from "../components/home/AiStep";
import { writeFlag } from "../lib/onboardingStorage";
import { REINFORCE_ALWAYS_FLAG } from "../lib/reinforcePreference";
import { ReviewPanel } from "../components/session/ReviewPanel";
import { AccountPage } from "../pages/AccountPage";
import { SettingsPage } from "../pages/SettingsPage";

const models = { topic_analysis: "m", session_plan: "m", session_content: "m" };
const included = { source: "ENV", provider: "GEMINI", bundled: true, free_ai: null, models, fallback_reason: null };
const ownKey = { source: "USER", provider: "GEMINI", models, fallback_reason: null };
const unavailable = { source: "UNAVAILABLE", provider: null, models, fallback_reason: "Conecta tu API key." };
const usage = (total: number) => ({ total, documents_used: 0, max_documents: 15, active_goals_used: 0, max_active_goals: 10 });
const config = (deployment_mode: string, free_credits_enabled: boolean) => ({
  deployment_mode,
  auth_mode: "demo",
  free_credits_enabled,
});

function show(node: React.ReactNode) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>{node}</MemoryRouter>
    </QueryClientProvider>,
  );
}

beforeEach(() => {
  vi.clearAllMocks();
  window.localStorage.clear();
  writeFlag(REINFORCE_ALWAYS_FLAG, null);
  api.getAppConfig.mockResolvedValue(config("saas", true));
  api.getAccountUsage.mockResolvedValue(usage(10));
  api.getLlmRuntime.mockResolvedValue(included);
  api.listProviderCatalog.mockResolvedValue([
    {
      provider: "GEMINI",
      label: "Gemini",
      requires_model_selection: false,
      default_model: "m",
      default_base_url: null,
      common_models: [],
      key_placeholder: "",
      requires_api_key: true,
      supports_model_discovery: false,
      supports_custom_base_url: false,
      allows_custom_model: false,
    },
  ]);
  api.listLlmCredentials.mockResolvedValue([]);
});

describe("free credits", () => {
  it.each([
    ["AiStep", <AiStep />],
    ["AccountPage", <AccountPage />],
    ["SettingsPage", <SettingsPage />],
  ])("shows the balance and the own-key notice in %s", async (_name, node) => {
    show(node);
    expect(await screen.findByText("IA incluida: 10 créditos; conecta tu clave para seguir sin gastar créditos.")).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: /precios|comprar/i })).not.toBeInTheDocument();
  });

  it("shows the included AI as the one in use and the own key as optional", async () => {
    show(<AiStep />);
    expect(await screen.findByRole("button", { name: "IA incluida (en uso)" })).toHaveAttribute("aria-pressed", "true");
    expect(screen.getByRole("button", { name: "Mi API key (opcional)" })).toHaveAttribute("aria-pressed", "false");
    expect(screen.getByText(/No necesitas conectar nada/)).toBeInTheDocument();
    expect(screen.queryByRole("group", { name: "Proveedores disponibles" })).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Mi API key (opcional)" }));
    expect(screen.getByRole("group", { name: "Proveedores disponibles" })).toBeInTheDocument();
  });

  it("offers only the own key in the AI step without credits left", async () => {
    api.getAccountUsage.mockResolvedValue(usage(0));
    api.getLlmRuntime.mockResolvedValue(unavailable);
    show(<AiStep />);
    expect(await screen.findByRole("button", { name: "Mi API key" })).toHaveAttribute("aria-pressed", "true");
    expect(screen.queryByRole("button", { name: /IA incluida/ })).not.toBeInTheDocument();
  });

  it("offers to connect a key when credits run out", async () => {
    api.getAccountUsage.mockResolvedValue(usage(0));
    api.getLlmRuntime.mockResolvedValue(unavailable);
    show(<CreditNotice />);
    expect(await screen.findByRole("link", { name: "Conectar mi clave" })).toHaveAttribute("href", "/settings");
    expect(screen.getByText("IA incluida: 0 créditos")).toBeInTheDocument();
  });

  it("says the learner's own key spends nothing", async () => {
    api.getLlmRuntime.mockResolvedValue(ownKey);
    show(<CreditNotice />);
    expect(await screen.findByText(/Usas tu clave: no gastas créditos/)).toHaveTextContent("10 créditos");
    expect(screen.queryByRole("link")).not.toBeInTheDocument();
  });

  it.each([
    ["saas without free credits", config("saas", false)],
    ["self-hosted", config("self_hosted", false)],
  ])("shows nothing in %s", async (_name, value) => {
    api.getAppConfig.mockResolvedValue(value);
    const { container } = show(<CreditNotice />);
    await waitFor(() => expect(api.getAppConfig).toHaveBeenCalled());
    await new Promise((resolve) => setTimeout(resolve, 0));
    expect(container).toBeEmptyDOMElement();
    expect(api.getAccountUsage).not.toHaveBeenCalled();
    expect(api.getLlmRuntime).not.toHaveBeenCalled();
  });

  it("blocks the reinforcement without credits and never auto-starts it", async () => {
    writeFlag(REINFORCE_ALWAYS_FLAG, "1");
    api.getAccountUsage.mockResolvedValue(usage(0));
    api.getLlmRuntime.mockResolvedValue(unavailable);
    show(<ReviewPanel session={{ id: 7, reinforcement_status: "NONE", reinforcement_error: "" } as SessionDetailDTO} />);
    expect(await screen.findByRole("link", { name: "Conectar mi clave" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Reforzar con IA" })).toBeDisabled();
    expect(api.startReinforcement).not.toHaveBeenCalled();
  });

  it("re-reads the balance after starting a reinforcement", async () => {
    api.startReinforcement.mockResolvedValue({ id: 7, reinforcement_status: "PROCESSING" });
    show(<ReviewPanel session={{ id: 7, reinforcement_status: "FAILED", reinforcement_error: "" } as SessionDetailDTO} />);
    await screen.findByRole("button", { name: "Reintentar con IA" });
    await waitFor(() => expect(api.getAccountUsage).toHaveBeenCalledTimes(1));
    fireEvent.click(screen.getByRole("button", { name: "Reintentar con IA" }));
    await waitFor(() => expect(api.getAccountUsage).toHaveBeenCalledTimes(2));
  });

  it("shows the server message of LLM_UNAVAILABLE", () => {
    const error = {
      isAxiosError: true,
      response: {
        status: 502,
        data: {
          detail: "Conecta tu API key en Conectar IA.",
          code: "LLM_UNAVAILABLE",
          provider: null,
          upstream_status: null,
          retryable: false,
          retry_after_seconds: null,
        },
      },
    };
    expect(getApiErrorMessage(error, "otro")).toBe("Conecta tu API key en Conectar IA.");
  });
});
