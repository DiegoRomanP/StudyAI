import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { FigureStimulus, LessonStimulus, SvgStimulus } from "../../api/adaptiveLearning";
import { apiClient } from "../../api/client";
import { StimulusCard } from "./LessonBlocks";

const base = { title: "Ciclo del agua", objective_ids: ["ciclo"] };
const figure: FigureStimulus = {
  ...base,
  id: "figura",
  kind: "figure",
  origin: "derived",
  source_id: "fragment-1",
  asset_id: 7,
  text_alternative: "Diagrama del libro.",
};

function renderCard(stimulus: LessonStimulus) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <StimulusCard stimulus={stimulus} />
    </QueryClientProvider>,
  );
}

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

describe("StimulusCard images", () => {
  it("shows an AI drawing only as an image data URI, never as inline markup", () => {
    const svg: SvgStimulus = {
      ...base,
      id: "dibujo",
      kind: "svg",
      origin: "generated_example",
      svg: "<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 10 10'><text>Nube → lluvia</text></svg>",
      text_alternative: "Nube y lluvia.",
    };
    const { container } = renderCard(svg);

    const image = screen.getByRole("img", { name: "Nube y lluvia." });
    expect(image.getAttribute("src")).toMatch(/^data:image\/svg\+xml;base64,/);
    expect(atob(image.getAttribute("src")!.split(",")[1])).toContain("Nube");
    expect(container.querySelector("svg text")).toBeNull();
  });

  it("downloads a document figure through the authenticated client and shows it as a blob", async () => {
    const get = vi.spyOn(apiClient, "get").mockResolvedValue({ data: new Blob(["png"]) });
    vi.stubGlobal("URL", Object.assign(URL, { createObjectURL: () => "blob:figure-7", revokeObjectURL: vi.fn() }));

    renderCard(figure);

    const image = await screen.findByRole("img", { name: "Diagrama del libro." });
    expect(image.getAttribute("src")).toBe("blob:figure-7");
    expect(get).toHaveBeenCalledWith("/documents/figures/7", { responseType: "blob" });
  });

  it("says so when the figure cannot be downloaded", async () => {
    vi.spyOn(apiClient, "get").mockRejectedValue(new Error("404"));

    renderCard(figure);

    expect(await screen.findByText("No se pudo cargar la figura.")).toBeInTheDocument();
  });
});
