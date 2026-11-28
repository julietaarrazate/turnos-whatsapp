import { expect, test } from "@playwright/test";

import { eventInProduction, login } from "./helpers";

test("pagos y cobros: seña al proveedor, cobro del cliente y la caja del evento", async ({ page }, testInfo) => {
  await login(page);
  const suffix = `${testInfo.project.name}-plata-${Date.now()}`;
  const eventId = await eventInProduction(page.request, suffix);
  await page.goto(`/events/${eventId}`);
  await page.getByRole("link", { name: "Pagos y cobros" }).click();
  await expect(page).toHaveURL(new RegExp(`/events/${eventId}/payments$`));

  // Seña ya pagada al proveedor.
  const supplier = page.locator("article", { hasText: `Sonido ${suffix}` });
  await supplier.getByRole("button", { name: "Pago" }).click();
  const payForm = supplier.getByRole("form", { name: "Nuevo pago" });
  await payForm.getByLabel("Monto").fill("300");
  await payForm.getByLabel("Ya lo pagué").check();
  await payForm.getByRole("button", { name: "Guardar" }).click();
  await expect(supplier.getByText(/^Pagado el/)).toBeVisible();

  // Anticipo del cliente: programado y después cobrado.
  const client = page.locator("article", { hasText: `Cliente ${suffix}` });
  await client.getByRole("button", { name: "Cobro" }).click();
  const collectForm = client.getByRole("form", { name: "Nuevo cobro" });
  await collectForm.getByLabel("Monto").fill("1.000");
  await collectForm.getByRole("button", { name: "Guardar" }).click();
  await expect(client.getByText(/^Vence el/)).toBeVisible();
  await client.getByRole("button", { name: "Cobrado hoy" }).click();
  await expect(client.getByText(/^Cobrado el/)).toBeVisible();
  // La constancia del cobro sale en PDF con la plantilla de la productora.
  const receipt = await page.request.get((await client.getByRole("link", { name: /^Constancia/ }).getAttribute("href"))!);
  expect(receipt.headers()["content-type"]).toBe("application/pdf");

  // Caja: 1000 cobrado - 300 pagado.
  await expect(page.getByText("$ 700,00")).toBeVisible();
});
