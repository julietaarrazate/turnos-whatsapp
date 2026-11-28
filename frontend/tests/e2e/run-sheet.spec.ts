import { expect, test } from "@playwright/test";

import { eventInProduction, login } from "./helpers";

test("hoja de ruta: fechas, proveedores con contacto, sin costos y lista para WhatsApp", async ({ page }, testInfo) => {
  await login(page);
  const suffix = `${testInfo.project.name}-ruta-${Date.now()}`;
  const eventId = await eventInProduction(page.request, suffix);
  await page.goto(`/events/${eventId}`);
  await page.getByRole("link", { name: "Hoja de ruta" }).click();
  await expect(page).toHaveURL(new RegExp(`/events/${eventId}/run-sheet$`));

  await expect(page.getByRole("heading", { name: "Fechas" })).toBeVisible();
  await expect(page.getByText(`Sonido ${suffix}`)).toBeVisible();
  await expect(page.getByRole("link", { name: /Lucía Gómez/ })).toHaveAttribute("href", /^tel:/);
  await expect(page.getByText("Pedir planos")).toBeVisible();
  await expect(page.locator("main")).not.toContainText("$");

  const href = await page.getByRole("link", { name: "Mandar por WhatsApp" }).getAttribute("href");
  expect(href).toMatch(/^https:\/\/wa\.me\/\?text=/);
  const text = decodeURIComponent(href!.split("text=")[1]);
  expect(text).toContain(`Fiesta ${suffix}`);
  expect(text).toContain("Lucía Gómez");
  expect(text).not.toContain("1000");
});
