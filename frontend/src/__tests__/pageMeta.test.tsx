import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, renderHook, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

const auth = vi.hoisted(() => ({
  getSession: vi.fn(),
  onAuthStateChange: vi.fn(),
}));
const api = vi.hoisted(() => ({ getAppConfig: vi.fn(), submitContact: vi.fn() }));

vi.mock("../lib/supabase", () => ({ supabase: { auth } }));
vi.mock("../api/endpoints", () => ({ api }));

import { usePageMeta } from "../lib/pageMeta";
import { LoginPage } from "../pages/LoginPage";
import { NotFoundPage } from "../pages/NotFoundPage";
import { SignupPage } from "../pages/SignupPage";
import { ComplaintsPage } from "../pages/legal/ComplaintsPage";
import { PrivacyPage } from "../pages/legal/PrivacyPage";
import { TermsPage } from "../pages/legal/TermsPage";

const head = (selector: string, attr = "content") => document.head.querySelector(selector)?.getAttribute(attr);

function renderAt(path: string) {
  render(
    <QueryClientProvider client={new QueryClient()}>
      <MemoryRouter initialEntries={[path]} future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>
        <Routes>
          <Route path="/login" element={<LoginPage />} />
          <Route path="/registro" element={<SignupPage />} />
          <Route path="/terminos" element={<TermsPage />} />
          <Route path="/privacidad" element={<PrivacyPage />} />
          <Route path="/contacto" element={<ComplaintsPage />} />
          <Route path="*" element={<NotFoundPage />} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

beforeEach(() => {
  vi.clearAllMocks();
  document.head.innerHTML = "";
  api.getAppConfig.mockResolvedValue({ deployment_mode: "saas", auth_mode: "supabase" });
  auth.getSession.mockResolvedValue({ data: { session: null } });
  auth.onAuthStateChange.mockReturnValue({ data: { subscription: { unsubscribe: vi.fn() } } });
});

describe("usePageMeta", () => {
  it("drops the previous description when the page declares none", () => {
    const { rerender } = renderHook((meta: { title: string; description?: string }) => usePageMeta(meta), {
      initialProps: { title: "A", description: "Texto" } as { title: string; description?: string },
    });
    rerender({ title: "B" });
    expect(document.head.querySelector('meta[name="description"]')).toBeNull();
  });

  it("sets title, description, canonical and open graph tags", () => {
    renderHook(() => usePageMeta({ title: "Demo | StudyInFlow", description: "Texto", path: "/demo" }));
    expect(document.title).toBe("Demo | StudyInFlow");
    expect(head('meta[name="description"]')).toBe("Texto");
    expect(head('meta[property="og:title"]')).toBe("Demo | StudyInFlow");
    expect(head('meta[property="og:description"]')).toBe("Texto");
    expect(head('link[rel="canonical"]', "href")).toBe("https://studyinflow.app/demo");
    expect(head('meta[property="og:url"]')).toBe("https://studyinflow.app/demo");
    expect(document.head.querySelector('meta[name="robots"]')).toBeNull();
  });

  it("marks noindex pages and drops the canonical when there is no path", () => {
    renderHook(() => usePageMeta({ title: "Privada", noindex: true }));
    expect(head('meta[name="robots"]')).toBe("noindex, nofollow");
    expect(document.head.querySelector('link[rel="canonical"]')).toBeNull();
  });

  it("removes the robots tag when an indexable page follows a noindex one", () => {
    const { rerender } = renderHook((props: { noindex: boolean }) => usePageMeta({ title: "X", path: "/", ...props }), {
      initialProps: { noindex: true },
    });
    rerender({ noindex: false });
    expect(document.head.querySelector('meta[name="robots"]')).toBeNull();
  });
});

describe("page metadata per route", () => {
  it("/registro is noindex with its own title and description", async () => {
    renderAt("/registro");
    await waitFor(() => expect(document.title).toBe("Crea tu cuenta gratis | StudyInFlow"));
    expect(head('meta[name="robots"]')).toBe("noindex, nofollow");
    expect(head('meta[name="description"]')).toMatch(/10 créditos gratis de IA/);
  });

  it("/login is noindex", async () => {
    renderAt("/login");
    await waitFor(() => expect(head('meta[name="robots"]')).toBe("noindex, nofollow"));
  });

  it("an unknown route is noindex", () => {
    renderAt("/no-existe");
    expect(head('meta[name="robots"]')).toBe("noindex, nofollow");
  });

  it.each([
    ["/terminos", "Términos y condiciones | StudyInFlow"],
    ["/privacidad", "Política de privacidad | StudyInFlow"],
    ["/contacto", "Contacto y reporte de problemas | StudyInFlow"],
  ])("%s declares its canonical, title and description", (path, title) => {
    renderAt(path);
    expect(document.title).toBe(title);
    expect(head('link[rel="canonical"]', "href")).toBe(`https://studyinflow.app${path}`);
    expect(head('meta[name="description"]')).toBeTruthy();
    expect(document.head.querySelector('meta[name="robots"]')).toBeNull();
  });
});
