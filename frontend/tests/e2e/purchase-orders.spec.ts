import { expect, test } from "@playwright/test";

import { eventInProduction, login } from "./helpers";

test("orden de compra: se emite desde la lista de contratación y se manda por WhatsApp", async ({ page }, testInfo) => {
  await login(page);
  const suffix = `${testInfo.project.name}-oc-${Date.now()}`;
  const eventId = await eventInProduction(page.request, suffix);
  await page.goto(`/events/${eventId}/production`);

  await page.getByRole("button", { name: "Orden de compra" }).click();
  const form = page.getByRole("form", { name: `Orden de compra para Sonido ${suffix}` });
  await form.getByLabel("Nota (opcional)").fill("Entregar por el portón 3");
  await form.getByRole("button", { name: "Emitir orden" }).click();

  const orders = page.getByRole("region", { name: "Órdenes de compra" });
  await expect(orders.getByText(new RegExp(`OC Nº \\d+ · Sonido ${suffix}`))).toBeVisible();
  const href = await orders.getByRole("link", { name: "Mandar" }).getAttribute("href");
  expect(href).toMatch(/^https:\/\/wa\.me\/5491155550000\?text=/); // al teléfono del contacto
  expect(decodeURIComponent(href!.split("text=")[1])).toContain("Entregar por el portón 3");
  const pdf = await page.request.get((await orders.getByRole("link", { name: "PDF" }).getAttribute("href"))!);
  expect(pdf.headers()["content-type"]).toBe("application/pdf");
});
