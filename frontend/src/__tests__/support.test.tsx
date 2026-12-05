import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";

import { AppShell } from "../components/AppShell";
import { SupportLink } from "../components/support/SupportLink";

function renderShell(chrome: "default" | "focus") {
  return render(
    <MemoryRouter future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>
      <AppShell chrome={chrome} footer={<SupportLink />}>
        <h1>Contenido de prueba</h1>
      </AppShell>
    </MemoryRouter>,
  );
}

afterEach(() => vi.unstubAllEnvs());

describe("support link and ad slot", () => {
  it.each(["", "http://ko-fi.com/x", "javascript:alert(1)"])("renders no link for %j", (url) => {
    vi.stubEnv("VITE_SUPPORT_URL", url);
    renderShell("default");

    expect(screen.queryByRole("link", { name: /Apoyar/ })).not.toBeInTheDocument();
    expect(screen.queryByRole("complementary", { name: "Publicidad" })).not.toBeInTheDocument();
  });

  it("shows both when enabled, and neither in focus chrome", () => {
    vi.stubEnv("VITE_SUPPORT_URL", "https://ko-fi.com/x");
    vi.stubEnv("VITE_ADS_ENABLED", "true");
    const view = renderShell("default");

    expect(screen.getByRole("link", { name: /Apoyar/ })).toHaveAttribute("rel", "noopener noreferrer");
    expect(screen.getByRole("complementary", { name: "Publicidad" })).toBeInTheDocument();
    view.unmount();
    renderShell("focus");

    expect(screen.queryByRole("link", { name: /Apoyar/ })).not.toBeInTheDocument();
    expect(screen.queryByRole("complementary", { name: "Publicidad" })).not.toBeInTheDocument();
  });
});
