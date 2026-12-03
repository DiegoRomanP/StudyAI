import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

const api = vi.hoisted(() => ({
  getAppConfig: vi.fn(),
  getAccountMe: vi.fn(),
  getCredits: vi.fn(),
  getAdminOverview: vi.fn(),
  getAdminUsers: vi.fn(),
  getAdminUserDetail: vi.fn(),
  adjustAdminUserCredits: vi.fn(),
  listPlans: vi.fn(),
  listDocuments: vi.fn(),
  listGoals: vi.fn(),
  getDashboard: vi.fn(),
  getLlmRuntime: vi.fn(),
}));

const authState = vi.hoisted(() => ({
  session: { user: { id: "user-1" }, access_token: "token-1" } as {
    user: { id: string };
    access_token: string;
  } | null,
  loading: false,
  signOut: vi.fn().mockResolvedValue(undefined),
}));

vi.mock("../api/endpoints", () => ({ api }));
vi.mock("../hooks/useAuth", () => ({
  useAuth: () => ({
    session: authState.session,
    user: authState.session?.user ?? null,
    loading: authState.loading,
    signOut: authState.signOut,
  }),
}));

import App from "../App";
import type { AdminOverviewDTO, AdminUserDetailDTO, AdminUsersPageDTO } from "../api/types";

const OVERVIEW_MOCK: AdminOverviewDTO = {
  days: 30,
  users: {
    total: 42,
    new: 8,
    verified: 35,
    active_pass: 5,
    paid_users: 11,
  },
  plans: {
    total: 100,
    processing: 2,
    ready: 90,
    failed: 8,
    failure_rate: 0.08,
  },
  llm_usage: {
    calls: 320,
    failed_calls: 4,
    input_tokens: 120000,
    output_tokens: 45000,
    cached_input_tokens: 15000,
    cost_usd: 1.2345,
    avg_cost_per_plan_usd: 0.0123,
    avg_cost_per_reinforcement_usd: 0.0045,
    by_model: [
      {
        provider: "ANTHROPIC",
        model: "claude-sonnet-4-5",
        calls: 320,
        failed_calls: 4,
        input_tokens: 120000,
        output_tokens: 45000,
        cached_input_tokens: 15000,
        cost_usd: 1.2345,
      },
    ],
    daily: [
      {
        date: "2026-12-02",
        calls: 40,
        failed_calls: 1,
        cost_usd: 0.25,
        new_users: 2,
        plans_created: 5,
      },
    ],
  },
  credits: {
    total_purchased_balance: 250,
    total_pass_balance: 80,
    granted_in_period: 120,
    spent_in_period: 95,
    admin_adjusted_in_period: 15,
  },
  orders: {
    paid_count: 14,
    pending_count: 2,
    failed_count: 1,
    revenue_cents: 29900,
    currency: "PEN",
  },
};

const USERS_PAGE_MOCK: AdminUsersPageDTO = {
  items: [
    {
      id: 7,
      email: "estudiante@studyinflow.app",
      is_admin: false,
      email_verified_at: "2026-11-20T10:00:00Z",
      created_at: "2026-11-20T09:00:00Z",
      credit_balance: 12,
      pass_credits: 5,
      pass_expires_at: null,
      tier: "free",
      plans_ready: 3,
      plans_failed: 1,
      llm_cost_usd: 0.045,
      paid_orders_count: 1,
      total_spent_cents: 1990,
    },
  ],
  total: 1,
  limit: 50,
  offset: 0,
};

const USER_DETAIL_MOCK: AdminUserDetailDTO = {
  user: USERS_PAGE_MOCK.items[0],
  ledger: [
    {
      id: 91,
      delta: 10,
      reason: "admin_adjustment",
      source: "purchased",
      reference_type: null,
      reference_id: null,
      balance_after: 12,
      actor_user_id: 1,
      note: "Compensación por caída de proveedor",
      created_at: "2026-12-01T15:00:00Z",
    },
  ],
  orders: [
    {
      id: 33,
      product_code: "pack_20",
      status: "paid",
      amount_cents: 1990,
      currency: "PEN",
      gateway: "mercadopago",
      created_at: "2026-11-25T12:00:00Z",
      paid_at: "2026-11-25T12:01:00Z",
    },
  ],
  plans: [
    {
      id: 51,
      title: "Cálculo Integral",
      status: "READY",
      created_at: "2026-11-28T08:00:00Z",
    },
  ],
  llm_totals: {
    calls: 15,
    failed_calls: 0,
    input_tokens: 6000,
    output_tokens: 2100,
    cached_input_tokens: 500,
    cost_usd: 0.045,
  },
};

function renderAt(path = "/admin") {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter
        initialEntries={[path]}
        future={{ v7_startTransition: true, v7_relativeSplatPath: true }}
      >
        <App />
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

beforeEach(() => {
  vi.clearAllMocks();
  authState.session = { user: { id: "user-1" }, access_token: "token-1" };
  authState.loading = false;
  api.getAppConfig.mockResolvedValue({
    deployment_mode: "saas",
    auth_mode: "supabase",
    billing_enabled: true,
    signup_bonus_credits: 5,
  });
  api.getCredits.mockResolvedValue({
    purchased: 10,
    pass: 0,
    pass_expires_at: null,
    total: 10,
    tier: "free",
    free_plans_remaining: 0,
    max_documents: 3,
    max_active_goals: 1,
    documents_used: 0,
    active_goals_used: 0,
  });
  api.getAccountMe.mockResolvedValue({
    id: 1,
    email: "admin@studyinflow.app",
    is_admin: true,
    created_at: "2026-11-01T00:00:00Z",
  });
  api.getAdminOverview.mockResolvedValue(OVERVIEW_MOCK);
  api.getAdminUsers.mockResolvedValue(USERS_PAGE_MOCK);
  api.getAdminUserDetail.mockResolvedValue(USER_DETAIL_MOCK);
  api.adjustAdminUserCredits.mockResolvedValue({
    ledger_entry: {
      id: 92,
      delta: 15,
      reason: "admin_adjustment",
      source: "purchased",
      reference_type: null,
      reference_id: null,
      balance_after: 27,
      actor_user_id: 1,
      note: "Bono de soporte",
      created_at: "2026-12-03T18:00:00Z",
    },
    credit_balance: 27,
    pass_credits: 5,
    total_credits: 32,
  });
  api.listPlans.mockResolvedValue([]);
  api.listDocuments.mockResolvedValue([]);
  api.listGoals.mockResolvedValue([]);
  api.getDashboard.mockResolvedValue({
    scores: [],
    weak_topics: [],
    upcoming_reviews: [],
    sessions_completed: 0,
    average_score: 0,
  });
  api.getLlmRuntime.mockResolvedValue({
    source: "MOCK",
    provider: null,
    models: { topic_analysis: "simulado", session_plan: "simulado", session_content: "simulado" },
    fallback_reason: null,
  });
});

describe("AdminPage and RequireAdmin", () => {
  it("renders NotFoundPage and hides the admin nav link for non-admin users", async () => {
    api.getAccountMe.mockResolvedValue({
      id: 7,
      email: "estudiante@studyinflow.app",
      is_admin: false,
      created_at: "2026-11-20T09:00:00Z",
    });

    renderAt("/admin");

    expect(await screen.findByRole("heading", { name: "No encontramos esa página" })).toBeInTheDocument();
    const nav = screen.getByRole("navigation", { name: "Navegación principal" });
    expect(within(nav).queryByRole("link", { name: "Administración" })).not.toBeInTheDocument();
    expect(api.getAdminOverview).not.toHaveBeenCalled();
  });

  it("does not call /account/me in demo mode and blocks /admin with NotFoundPage", async () => {
    authState.session = null;
    api.getAppConfig.mockResolvedValue({
      deployment_mode: "self_hosted",
      auth_mode: "none",
      billing_enabled: false,
      signup_bonus_credits: 5,
    });

    renderAt("/admin");

    expect(await screen.findByRole("heading", { name: "No encontramos esa página" })).toBeInTheDocument();
    expect(api.getAccountMe).not.toHaveBeenCalled();
  });

  it("renders admin overview KPIs, model breakdown, daily series, and switches period", async () => {
    renderAt("/admin");

    expect(await screen.findByRole("heading", { name: "Administración" })).toBeInTheDocument();
    const nav = screen.getByRole("navigation", { name: "Navegación principal" });
    expect(within(nav).getByRole("link", { name: "Administración" })).toHaveAttribute(
      "aria-current",
      "page",
    );

    expect(await screen.findAllByText("$1.2345")).toHaveLength(2);
    expect(screen.getByText("claude-sonnet-4-5")).toBeInTheDocument();
    expect(screen.getByText("90 listos · 2 en proceso · 8 fallidos (8.0% fallo)")).toBeInTheDocument();
    expect(screen.getByText("330")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "7d" }));
    await waitFor(() => {
      expect(api.getAdminOverview).toHaveBeenCalledWith(7);
    });

    fireEvent.click(screen.getByRole("button", { name: "Todo" }));
    await waitFor(() => {
      expect(api.getAdminOverview).toHaveBeenCalledWith(0);
    });
  });

  it("searches users and opens user detail with ledger audit notes", async () => {
    renderAt("/admin");

    expect(await screen.findByText("estudiante@studyinflow.app")).toBeInTheDocument();

    const searchInput = screen.getByLabelText("Buscar usuario");
    fireEvent.change(searchInput, { target: { value: "estudiante" } });

    await waitFor(() => {
      expect(api.getAdminUsers).toHaveBeenCalledWith("estudiante", 50, 0);
    });

    fireEvent.click(screen.getByRole("button", { name: "Ver detalle" }));

    expect(await screen.findByText("Detalle de estudiante@studyinflow.app")).toBeInTheDocument();
    expect(screen.getByText("Cálculo Integral")).toBeInTheDocument();
    expect(screen.getByText(/Compensación por caída de proveedor/)).toBeInTheDocument();
  });

  it("validates and submits credit adjustment with idempotency_key", async () => {
    const uuidSpy = vi
      .spyOn(crypto, "randomUUID")
      .mockReturnValue("11111111-2222-4333-8444-555555555555");

    renderAt("/admin");

    expect(await screen.findByText("estudiante@studyinflow.app")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Ver detalle" }));
    expect(await screen.findByText("Detalle de estudiante@studyinflow.app")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Ajustar créditos" }));

    const dialog = await screen.findByRole("dialog", { name: "Ajustar créditos" });
    expect(within(dialog).getByText("12 →")).toBeInTheDocument();
    expect(within(dialog).getByText("22")).toBeInTheDocument();

    const deltaInput = within(dialog).getByLabelText("Ajuste de créditos");
    const noteInput = within(dialog).getByLabelText("Motivo del ajuste");
    const submitBtn = within(dialog).getByRole("button", { name: "Confirmar ajuste" });

    fireEvent.change(deltaInput, { target: { value: "-20" } });
    expect(within(dialog).getByText("-8")).toBeInTheDocument();
    expect(submitBtn).toBeDisabled();

    fireEvent.change(deltaInput, { target: { value: "15" } });
    expect(within(dialog).getByText("27")).toBeInTheDocument();
    fireEvent.change(noteInput, { target: { value: "Bono de soporte" } });
    expect(submitBtn).not.toBeDisabled();

    fireEvent.click(submitBtn);

    await waitFor(() => {
      expect(api.adjustAdminUserCredits).toHaveBeenCalledWith(7, {
        delta: 15,
        note: "Bono de soporte",
        idempotency_key: "11111111-2222-4333-8444-555555555555",
      });
    });

    await waitFor(() => {
      expect(screen.queryByRole("dialog", { name: "Ajustar créditos" })).not.toBeInTheDocument();
    });

    uuidSpy.mockRestore();
  });
});
