// @vitest-environment node
import { beforeAll, describe, expect, it } from "vitest";

import { MAX_DIRECT_UPLOAD_BYTES, MAX_PDF_PAGES } from "../lib/documentValidation";
import { needsPdfConversion, pdfToMarkdown } from "../lib/pdfToMarkdown";

type Line = [text: string, size: number, y: number];

const stream = (body: string, dictionary = "") =>
  `<< /Length ${body.length} ${dictionary}>>\nstream\n${body}\nendstream`;

function buildPdf(pages: Line[][], { imageBytes = 0, trailer = "", extra = [] as string[] } = {}): File {
  const image = stream("\x7f".repeat(imageBytes || 3), `/Type /XObject /Subtype /Image /Width ${(imageBytes || 3) / 3} /Height 1 /ColorSpace /DeviceRGB /BitsPerComponent 8 `);
  const firstPage = 5 + extra.length;
  const objects = [
    "<< /Type /Catalog /Pages 2 0 R >>",
    `<< /Type /Pages /Count ${pages.length} /Kids [${pages.map((_, i) => `${firstPage + i * 2} 0 R`).join(" ")}] >>`,
    "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>",
    image,
    ...extra,
    ...pages.flatMap((lines, i) => [
      `<< /Type /Page /Parent 2 0 R /MediaBox [0 0 600 800] /Resources << /Font << /F1 3 0 R >> /XObject << /I 4 0 R >> >> /Contents ${firstPage + i * 2 + 1} 0 R >>`,
      stream(`q 10 0 0 10 500 10 cm /I Do Q\n${lines.map(([text, size, y]) => `BT /F1 ${size} Tf 40 ${y} Td (${text.replace(/[\\()]/g, "\\$&")}) Tj ET`).join("\n")}`),
    ]),
  ];
  let body = "%PDF-1.4\n";
  const offsets = objects.map((object, i) => {
    const offset = body.length;
    body += `${i + 1} 0 obj\n${object}\nendobj\n`;
    return offset;
  });
  const xref = body.length;
  body += `xref\n0 ${objects.length + 1}\n0000000000 65535 f \n${offsets.map((o) => `${String(o).padStart(10, "0")} 00000 n \n`).join("")}`;
  body += `trailer\n<< /Size ${objects.length + 1} /Root 1 0 R ${trailer}>>\nstartxref\n${xref}\n%%EOF`;
  return new File([Buffer.from(body, "latin1")], "Apuntes.PDF", { type: "application/pdf" });
}

beforeAll(async () => {
  Object.assign(globalThis, { pdfjsWorker: await import("pdfjs-dist/legacy/build/pdf.worker.min.mjs") });
});

describe("needsPdfConversion", () => {
  it("only converts PDFs heavier than the direct upload limit", () => {
    expect(needsPdfConversion({ name: "a.pdf", size: MAX_DIRECT_UPLOAD_BYTES })).toBe(false);
    expect(needsPdfConversion({ name: "a.PDF", size: MAX_DIRECT_UPLOAD_BYTES + 1 })).toBe(true);
    expect(needsPdfConversion({ name: "a.md", size: MAX_DIRECT_UPLOAD_BYTES + 1 })).toBe(false);
  });
});

describe("pdfToMarkdown", () => {
  it("turns a PDF over 4 MB into a light .md that keeps all the text of every page in order", async () => {
    const pages: Line[][] = Array.from({ length: 12 }, (_, page) => [
      [`Capítulo ${page + 1}`, 24, 750],
      [`Sección ${page + 1} (introducción)`, 16, 710],
      [`Primera línea del párrafo ${page + 1} con acentos: ñandú, número, pingüino.`, 11, 680],
      [`Segunda línea del mismo párrafo ${page + 1}.`, 11, 666],
      [`Otro párrafo separado ${page + 1}.`, 11, 620],
      [`\x95 elemento con viñeta ${page + 1}`, 11, 590],
      [`1. elemento numerado ${page + 1}`, 11, 576],
    ]);
    const pdf = buildPdf(pages, { imageBytes: 4_500_000 });
    expect(pdf.size).toBeGreaterThan(MAX_DIRECT_UPLOAD_BYTES);

    const markdown = await pdfToMarkdown(pdf);
    const text = await markdown.text();

    expect(markdown.name).toBe("Apuntes.md");
    expect(markdown.size).toBeLessThanOrEqual(MAX_DIRECT_UPLOAD_BYTES);
    const words = (value: string) => value.split(/\s+/).filter(Boolean);
    expect(words(text.replace(/^(#+|-) /gm, ""))).toEqual(
      words(pages.flat().map(([line]) => line.replace("\x95", "")).join(" ")),
    );
    expect(text).toContain(
      "# Capítulo 1\n\n## Sección 1 (introducción)\n\nPrimera línea del párrafo 1 con acentos: ñandú, número, pingüino.\nSegunda línea del mismo párrafo 1.\n\nOtro párrafo separado 1.\n\n- elemento con viñeta 1\n1. elemento numerado 1\n\n# Capítulo 2",
    );
  });

  it("keeps a leading --- from being read as front matter by the server", async () => {
    const text = await (await pdfToMarkdown(buildPdf([[["--- inicio", 11, 700]]]))).text();
    expect(text.startsWith("---")).toBe(false);
    expect(text).toContain("--- inicio");
  });

  it("rejects a PDF without extractable text", async () => {
    await expect(pdfToMarkdown(buildPdf([[], []]))).rejects.toThrow(/no tiene texto/i);
  });

  it("rejects a corrupt PDF", async () => {
    await expect(pdfToMarkdown(new File(["%PDF-1.4 basura"], "roto.pdf"))).rejects.toThrow(/dañado/i);
  });

  it("rejects a password protected PDF", async () => {
    const key = `<${"ab".repeat(32)}>`;
    const pdf = buildPdf([[["secreto", 11, 700]]], {
      extra: [`<< /Filter /Standard /V 1 /R 2 /O ${key} /U ${key} /P -4 >>`],
      trailer: "/Encrypt 5 0 R /ID [<0011> <0011>] ",
    });
    await expect(pdfToMarkdown(pdf)).rejects.toThrow(/contraseña/i);
  });

  it("rejects a PDF whose text alone exceeds the limit", async () => {
    const page = Array.from({ length: 50 }, (_, i): Line => ["palabra ".repeat(60), 2, 780 - i * 15]);
    await expect(pdfToMarkdown(buildPdf(Array(MAX_PDF_PAGES).fill(page)))).rejects.toThrow(/aún pesa más de 4 MB/i);
  }, 60_000);

  it("converts a PDF with exactly the page limit and rejects one page more", async () => {
    const pages = (count: number) => buildPdf(Array(count).fill([["texto", 11, 700]]));
    await expect(pdfToMarkdown(pages(MAX_PDF_PAGES))).resolves.toBeInstanceOf(File);
    await expect(pdfToMarkdown(pages(MAX_PDF_PAGES + 1))).rejects.toThrow(
      "El PDF supera el máximo de 200 páginas. Divídelo en partes y súbelas por separado.",
    );
  });
});
