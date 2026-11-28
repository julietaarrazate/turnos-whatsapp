import { expect, test } from "@playwright/test";

import { H, login } from "./helpers";

test("plantilla de documentos: color, contacto y textos con vista previa en vivo", async ({ page }) => {
  await login(page);
  await page.goto("/settings/documents");
  await expect(page.getByRole("heading", { name: "Documentos" })).toBeVisible();

  await page.getByRole("button", { name: "Magenta" }).click();
  await page.getByLabel("Teléfono").fill("11 5555-0000");
  await page.getByLabel("Pie de página").fill("Productora Demo SA · CABA");
  const preview = page.getByLabel("Vista previa del documento");
  await expect(preview).toContainText("11 5555-0000");
  await expect(preview).toContainText("Productora Demo SA · CABA");
  await expect(preview).toContainText("Hecho con Handie");
  await page.getByRole("button", { name: "Guardar plantilla" }).click();
  await expect(page.getByText("Listo: los próximos documentos salen con esta plantilla.")).toBeVisible();

  const saved = await (await page.request.get("/api/v1/organization/branding", { headers: H })).json();
  expect(saved).toMatchObject({ color: "#c2338e", phone: "11 5555-0000" });
  // Se deja como estaba para el resto de las pruebas.
  await page.request.put("/api/v1/organization/branding", { headers: H, data: {} });
});
