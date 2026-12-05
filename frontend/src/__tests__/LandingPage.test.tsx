import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it } from "vitest";

import { LandingPage } from "../pages/LandingPage";

function renderLanding() {
  render(
    <MemoryRouter future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>
      <LandingPage />
    </MemoryRouter>,
  );
}

describe("LandingPage", () => {
  it("states the free credits, the 18+ requirement and that no purchases exist", () => {
    renderLanding();
    const text = document.body.textContent ?? "";

    expect(text).toMatch(/10 créditos gratis/);
    expect(text).toMatch(/18 años o más/);
    expect(text).toMatch(/No se venden ni se compran/);
    expect(screen.getByText(/Si tienes 18 años o más/).closest("details")).toBeNull();
  });

  it("presents the own API key as optional, never as a requirement", () => {
    renderLanding();
    const text = document.body.textContent ?? "";

    expect(screen.getByText("¿Necesito una API key?").closest("details")).toHaveTextContent(/^¿Necesito una API key\?No/);
    expect(text).toMatch(/Tu propia clave es opcional/);
    expect(text).not.toMatch(/Para generar planes con IA, sí/);
  });
});
