import { expect, test } from "@playwright/test";

import { arDate, eventInProduction, login } from "./helpers";

test("calendario: el evento aparece en su día y lleva a la ficha", async ({ page }, testInfo) => {
  await login(page);
  const suffix = `${testInfo.project.name}-cal-${Date.now()}`;
  const eventId = await eventInProduction(page.request, suffix); // empieza en 3 días
  const day = arDate(3);
  const [y, m, d] = day.split("-");

  await page.goto("/calendar");
  await expect(page.getByRole("heading", { name: "Calendario" })).toBeVisible();
  if (day.slice(0, 7) !== arDate(0).slice(0, 7)) await page.getByRole("button", { name: "Mes siguiente" }).click();

  await page.getByRole("gridcell", { name: new RegExp(`^${d}/${m}/${y}`) }).click();
  const link = page.getByRole("link", { name: new RegExp(`Fiesta ${suffix}`) });
  await expect(link).toBeVisible();
  await link.click();
  await expect(page).toHaveURL(new RegExp(`/events/${eventId}$`));
});
