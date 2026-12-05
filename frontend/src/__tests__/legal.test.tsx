import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

const api = vi.hoisted(() => ({ getAppConfig: vi.fn(), submitComplaint: vi.fn() }));
const submitMutate = vi.hoisted(() => vi.fn());
const useSubmitComplaintMock = vi.hoisted(() => vi.fn());

vi.mock("../api/endpoints", () => ({ api }));
vi.mock("../hooks/useContact", () => ({ useSubmitComplaint: useSubmitComplaintMock }));

import App from "../App";

function renderAt(path: string) {
  return render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } })}>
      <MemoryRouter initialEntries={[path]} future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>
        <App />
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

function expectNoLegacyPaymentTerms(container: HTMLElement) {
  const text = container.textContent ?? "";
  expect(text).not.toMatch(/Mercado Pago/i);
  expect(text).not.toMatch(/\bRUC\b/i);
  expect(text).not.toMatch(/\bPEN\b/);
  expect(text).not.toMatch(/\bIGV\b/);
  expect(text).not.toMatch(/S\//);
  expect(text).not.toMatch(/Monto reclamado/i);
  expect(text).not.toMatch(/Indecopi/i);
  expect(text).not.toMatch(/Libro de Reclamaciones/i);
}

beforeEach(() => {
  vi.clearAllMocks();
  api.getAppConfig.mockResolvedValue({ deployment_mode: "saas", auth_mode: "supabase" });
  useSubmitComplaintMock.mockReturnValue({
    mutate: submitMutate,
    data: undefined,
    isPending: false,
    isError: false,
    error: null,
  });
});

describe("legal pages", () => {
  it.each([
    ["/terminos", "Términos y condiciones"],
    ["/privacidad", "Política de privacidad"],
    ["/contacto", "Contacto y reporte de problemas"],
    ["/reclamaciones", "Contacto y reporte de problemas"],
  ])("%s renders without a session, without the draft notice or legacy billing text", (path, title) => {
    const { container } = renderAt(path);
    expect(screen.getByRole("heading", { level: 1, name: title })).toBeInTheDocument();
    expect(screen.queryByText(/Borrador pendiente/i)).not.toBeInTheDocument();
    expectNoLegacyPaymentTerms(container);
  });

  it("terms document the 5 BYOK providers, Fernet encryption, spending limits, and free sustainability model", () => {
    renderAt("/terminos");
    expect(screen.getByRole("heading", { level: 2, name: /Uso de tu propia clave de API \(BYOK\)/ })).toBeInTheDocument();
    expect(screen.getByRole("heading", { level: 2, name: /Gratuidad, donaciones y sostenibilidad/ })).toBeInTheDocument();
    const body = document.body.textContent ?? "";
    expect(body).toMatch(/Anthropic/);
    expect(body).toMatch(/OpenAI/);
    expect(body).toMatch(/Google Gemini/);
    expect(body).toMatch(/DeepSeek/);
    expect(body).toMatch(/xAI/);
    expect(body).toMatch(/Fernet/);
    expect(body).toMatch(/límites de gasto/i);
  });

  it("privacy announces AWS Lambda and documents exclusive user-chosen AI provider transfer, Fernet deletion, and contextual ads", () => {
    renderAt("/privacidad");
    const body = document.body.textContent ?? "";
    expect(body).toMatch(/AWS Lambda/);
    expect(body).toMatch(/exclusivamente al proveedor de IA/i);
    expect(body).toMatch(/Anthropic/);
    expect(body).toMatch(/OpenAI/);
    expect(body).toMatch(/Google/);
    expect(body).toMatch(/DeepSeek/);
    expect(body).toMatch(/xAI/);
    expect(body).toMatch(/Fernet/);
    expect(body).toMatch(/borra de forma\s+inmediata/i);
    expect(body).toMatch(/cero venta de datos personales/i);
  });

  it("privacy matches the deployed infrastructure and warns about a free Gemini key of the learner", () => {
    renderAt("/privacidad");
    const body = document.body.textContent ?? "";
    expect(body).toMatch(/AWS Lightsail/);
    expect(body).toMatch(/São Paulo/);
    for (const processor of [/Supabase/, /Cloudflare/, /R2/, /Resend/, /Gemini/]) expect(body).toMatch(processor);
    expect(body).toMatch(/registros\s+técnicos/i);
    expect(body).not.toMatch(/No conservamos registros/i);
    expect(body).toMatch(/10 por\s+usuario registrado/);
    expect(body).toMatch(/10 días hábiles/);
    expect(body).toMatch(/tu propia clave del nivel gratuito de Google Gemini[^.]*entrenar/i);
  });

  it("privacy describes the paid Gemini terms for the included AI", () => {
    renderAt("/privacidad");
    const body = document.body.textContent ?? "";
    expect(body).toMatch(/nivel de pago/);
    expect(body).toMatch(/no usa[^.]*para mejorar sus productos/);
    expect(body).toMatch(/tiempo limitado[^.]*abusos/);
    expect(body).toMatch(/transitoria[^.]*cualquier país/);
    expect(body).not.toMatch(/no te garantizamos/i);
  });

  it("privacy tells what deleting really removes", () => {
    renderAt("/privacidad");
    const body = document.body.textContent ?? "";
    expect(body).not.toMatch(/hasta que los borres/);
    expect(body).toMatch(/Eliminar una meta solo la oculta/);
  });

  it.each(["/terminos", "/privacidad"])("%s requires 18 years and has no parental consent", (path) => {
    renderAt(path);
    const body = document.body.textContent ?? "";
    expect(body).toMatch(/18 años/);
    expect(body).not.toMatch(/14 años|menor de 18, usa|tutor|autorización de tu/i);
  });

  it("terms do not promise a change notice that does not exist", () => {
    renderAt("/terminos");
    const body = document.body.textContent ?? "";
    expect(body).not.toMatch(/te avisaremos por correo o en la app/);
    expect(body).toMatch(/publicaremos la nueva versión en esta página/);
  });

  it.each(["/terminos", "/privacidad"])("%s names the controller and contact without pending markers", (path) => {
    renderAt(path);
    const body = document.body.textContent ?? "";
    expect(body).toMatch(/Diego Osvaldo Roman Palomino/);
    expect(body).toMatch(/diegoromanwork@gmail\.com/);
    expect(body).not.toMatch(/\[[^\]]*pendiente\]/i);
  });

  it("terms describe the 10 free credits and offer no purchase", () => {
    renderAt("/terminos");
    const body = document.body.textContent ?? "";
    expect(body).toMatch(/10 créditos gratuitos/);
    expect(body).toMatch(/no se venden ni se compran/);
    expect(body).not.toMatch(/debes conectar tu propia clave/);
  });

  it("the contact form sends compatible ComplaintCreate fields without amount or RUC", () => {
    renderAt("/reclamaciones");

    expect(screen.queryByLabelText(/Monto reclamado/i)).not.toBeInTheDocument();
    expect(screen.queryByLabelText(/DNI/i)).not.toBeInTheDocument();

    fireEvent.change(screen.getByLabelText("Nombre"), { target: { value: "Ana Pérez" } });
    fireEvent.change(screen.getByLabelText("Correo electrónico"), { target: { value: "ana@example.pe" } });
    fireEvent.change(screen.getByLabelText("Motivo"), { target: { value: "queja" } });
    fireEvent.change(screen.getByLabelText("Detalle"), { target: { value: "Error al abrir un plan." } });
    fireEvent.change(screen.getByLabelText("Respuesta o solución esperada"), { target: { value: "Revisar el problema." } });
    fireEvent.click(screen.getByRole("button", { name: "Enviar mensaje" }));

    expect(submitMutate).toHaveBeenCalledWith({
      name: "Ana Pérez",
      document_id: "N/A",
      address: "N/A",
      phone: "N/A",
      email: "ana@example.pe",
      kind: "queja",
      amount_cents: null,
      detail: "Error al abrir un plan.",
      request: "Revisar el problema.",
    });
  });

  it("shows the tracking code after submitting the contact form", () => {
    useSubmitComplaintMock.mockReturnValue({
      mutate: submitMutate,
      data: { code: "R-2026-000001", created_at: "2026-11-27T15:30:00" },
      isPending: false,
      isError: false,
      error: null,
    });
    renderAt("/reclamaciones");
    expect(screen.getByText("R-2026-000001")).toBeInTheDocument();
  });

  it("the landing footer links to terms and privacy", () => {
    renderAt("/");
    expect(screen.getByRole("link", { name: "Términos" })).toHaveAttribute("href", "/terminos");
    expect(screen.getByRole("link", { name: "Privacidad" })).toHaveAttribute("href", "/privacidad");
    expect(screen.getByRole("link", { name: "Contacto" })).toHaveAttribute("href", "/contacto");
    expect(screen.queryByRole("link", { name: /Precios|Beta gratuita/ })).not.toBeInTheDocument();
  });
});
