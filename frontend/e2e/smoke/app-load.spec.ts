import { expect, test } from "@playwright/test";

const apiOrigin = process.env.STUDYAI_QA_API_URL ?? "http://127.0.0.1:8002";

test("the production app loads the landing and enters the StudyInFlow home page", async ({ page }) => {
  const navigationResponse = await page.goto("/");
  expect(navigationResponse?.status()).toBe(200);
  await expect(page).toHaveURL(/\/$/);
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(
    "StudyInFlow Estudia de forma más inteligente, no más difícil.",
  );
  await expect(page).toHaveTitle("StudyInFlow · Estudia de forma más inteligente");
  await page.getByRole("link", { name: "Comenzar gratis" }).first().click();
  await expect(page).toHaveURL(/\/inicio$/);
  await expect(page.getByRole("heading", { name: "Tu camino de estudio de hoy" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Prepara tu plan de estudio" })).toBeVisible();
  await expect(page).toHaveTitle("Inicio | StudyInFlow");

  const documentsResponse = page.waitForResponse(
    (response) =>
      response.url() === new URL("/documents", apiOrigin).href &&
      response.request().method() === "GET",
  );
  await page
    .getByRole("navigation", { name: "Navegación principal" })
    .getByRole("link", { name: "Recursos" })
    .click();
  await expect(page).toHaveURL(/\/documents$/);

  const response = await documentsResponse;
  expect(response.status()).toBe(200);
  expect(await response.json()).toEqual([]);
  await expect(page.getByText("Aún no tienes documentos", { exact: true })).toBeVisible();
});
