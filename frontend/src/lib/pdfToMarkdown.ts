import type { TextItem } from "pdfjs-dist/types/src/display/api";

import { MAX_DIRECT_UPLOAD_BYTES, MAX_DIRECT_UPLOAD_MB, MAX_PDF_PAGES } from "./documentValidation";

interface Line {
  text: string;
  size: number;
  y: number;
}

const HEADING_RATIO = 1.15;
const MAX_HEADING_CHARS = 200;
const PARAGRAPH_GAP_RATIO = 1.8;
const BULLET = /^(?:[•◦▪‣●○■]\s*|[–*-]\s+)/;
const NUMBERED = /^\d{1,3}[.)]\s/;

class PdfConversionError extends Error {}

export function needsPdfConversion(file: Pick<File, "name" | "size">): boolean {
  return /\.pdf$/i.test(file.name) && file.size > MAX_DIRECT_UPLOAD_BYTES;
}

function toLines(items: TextItem[]): Line[] {
  const lines: Line[] = [];
  let parts: TextItem[] = [];

  function flush() {
    const text = parts.map((item) => item.str).join("").replace(/[\u0000-\u0008\u000b-\u001f]/g, "").trim();
    if (text) {
      const main = parts.reduce((a, b) => (b.str.trim().length > a.str.trim().length ? b : a));
      lines.push({ text, size: Math.round(main.height * 2) / 2, y: main.transform[5] });
    }
    parts = [];
  }

  for (const item of items) {
    const previous = parts.find((part) => part.str.trim());
    if (previous && item.str.trim() && Math.abs(item.transform[5] - previous.transform[5]) > previous.height / 2 + item.height / 2) {
      flush();
    }
    parts.push(item);
    if (item.hasEOL) flush();
  }
  flush();
  return lines;
}

function toMarkdown(pages: Line[][]): string {
  const weights = new Map<number, number>();
  for (const { size, text } of pages.flat()) weights.set(size, (weights.get(size) ?? 0) + text.length);
  const bodySize = [...weights].sort((a, b) => b[1] - a[1])[0]?.[0] ?? 0;
  const isHeading = ({ size, text }: Line) => size >= bodySize * HEADING_RATIO && text.length <= MAX_HEADING_CHARS;
  const headingSizes = [...new Set(pages.flat().filter(isHeading).map((line) => line.size))].sort((a, b) => b - a);

  const blocks: string[] = [];
  for (const lines of pages) {
    let previous: Line | undefined;
    let inList = false;
    for (const line of lines) {
      const gap = previous ? previous.y - line.y : 0;
      const adjacent = previous !== undefined && gap > 0 && gap <= line.size * PARAGRAPH_GAP_RATIO;
      const heading = isHeading(line);
      const listItem = !heading && (BULLET.test(line.text) || NUMBERED.test(line.text));
      const text = listItem ? line.text.replace(BULLET, "- ") : line.text;

      if (heading) {
        if (adjacent && previous?.size === line.size) blocks[blocks.length - 1] += ` ${text}`;
        else blocks.push(`${"#".repeat(Math.min(headingSizes.indexOf(line.size) + 1, 3))} ${text}`);
        inList = false;
      } else if (adjacent && previous && !isHeading(previous) && (inList || !listItem)) {
        blocks[blocks.length - 1] += `\n${text}`;
      } else {
        blocks.push(text);
        inList = listItem;
      }
      previous = line;
    }
  }
  const markdown = blocks.join("\n\n");
  return markdown.startsWith("---") ? `\n${markdown}` : markdown;
}

async function readPages(data: Uint8Array): Promise<Line[][]> {
  const [pdfjs, worker] = await Promise.all([
    import("pdfjs-dist/legacy/build/pdf.mjs"),
    import("pdfjs-dist/legacy/build/pdf.worker.min.mjs?url"),
  ]);
  pdfjs.GlobalWorkerOptions.workerSrc = worker.default;
  const task = pdfjs.getDocument({ data, verbosity: pdfjs.VerbosityLevel.ERRORS });
  try {
    const document = await task.promise;
    if (document.numPages > MAX_PDF_PAGES) {
      throw new PdfConversionError(`El PDF supera el máximo de ${MAX_PDF_PAGES} páginas. Divídelo en partes y súbelas por separado.`);
    }
    const pages: Line[][] = [];
    for (let number = 1; number <= document.numPages; number++) {
      const page = await document.getPage(number);
      const { items } = await page.getTextContent();
      pages.push(toLines(items.filter((item): item is TextItem => "str" in item)));
      page.cleanup();
    }
    return pages;
  } finally {
    await task.destroy();
  }
}

function readFailure(error: unknown): PdfConversionError {
  if (error instanceof PdfConversionError) return error;
  const name = error instanceof Error ? error.name : "";
  if (name === "PasswordException") return new PdfConversionError("El PDF está protegido con contraseña. Quítala y vuelve a subirlo.");
  if (name === "InvalidPDFException") return new PdfConversionError("El PDF está dañado o no es un PDF válido.");
  return new PdfConversionError("No se pudo convertir el PDF a texto. Recarga la página e inténtalo de nuevo.");
}

export async function pdfToMarkdown(file: File): Promise<File> {
  const pages = await file
    .arrayBuffer()
    .then((buffer) => readPages(new Uint8Array(buffer)))
    .catch((error: unknown) => {
      throw readFailure(error);
    });
  if (pages.every((lines) => lines.length === 0)) {
    throw new PdfConversionError("El PDF no tiene texto seleccionable (parece escaneado). Pásale un OCR y vuelve a subirlo.");
  }
  const markdown = new File([toMarkdown(pages)], file.name.replace(/\.pdf$/i, ".md"), { type: "text/markdown" });
  if (markdown.size > MAX_DIRECT_UPLOAD_BYTES) {
    throw new PdfConversionError(`El texto de este PDF aún pesa más de ${MAX_DIRECT_UPLOAD_MB} MB. Divídelo en partes y súbelas por separado.`);
  }
  return markdown;
}
