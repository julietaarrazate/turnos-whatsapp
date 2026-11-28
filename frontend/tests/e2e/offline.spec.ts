import { expect, test } from "@playwright/test";

import { eventInProduction, login } from "./helpers";

test("sin señal: la hoja de ruta abre con lo guardado y el gasto anotado se manda al volver", async ({ page, context }, testInfo) => {
  await login(page);
  const suffix = `${testInfo.project.name}-offline-${Date.now()}`;
  const eventId = await eventInProduction(page.request, suffix);

  // Con señal: se abren la hoja de ruta y los gastos (quedan guardados en el celu).
  await page.goto(`/events/${eventId}/run-sheet`);
  await page.evaluate(async () => {
    await navigator.serviceWorker.ready;
  });
  await page.reload(); // ya controlada por el service worker: guarda la pantalla
  await expect(page.getByText(`Sonido ${suffix}`)).toBeVisible();
  await page.getByRole("link", { name: "Gastos" }).click();
  await expect(page.getByRole("button", { name: "Gasto", exact: true })).toBeVisible();
  await page.getByRole("link", { name: "Hoja de ruta" }).click();
  await expect(page.getByText(`Sonido ${suffix}`)).toBeVisible();
  await page.waitForTimeout(2_000); // se guarda en el celu con un respiro

  // Sin señal: abre igual, con el aviso.
  await context.setOffline(true);
  await page.reload();
  await expect(page.getByText(/^Sin señal: ves lo último/)).toBeVisible();
  await expect(page.getByText(`Sonido ${suffix}`)).toBeVisible();

  await page.getByRole("link", { name: "Gastos" }).click();
  const form = page.getByRole("form", { name: "Nuevo gasto" });
  await form.getByRole("textbox", { name: "Monto" }).fill("1.234");
  await form.getByLabel("Descripción").fill(`Flete ${suffix}`);
  await form.getByLabel("Categoría").selectOption({ index: 1 });
  await form.getByRole("button", { name: "Guardar gasto" }).click();
  await expect(page.getByText(/el gasto quedó guardado en el celu/)).toBeVisible();
  await expect(page.getByText(/1 cosa anotada sin enviar/)).toBeVisible();

  // Vuelve la señal: se manda solo y aparece en los gastos.
  await context.setOffline(false);
  await expect(page.getByText(/1 cosa anotada sin enviar/)).toBeHidden({ timeout: 15_000 });
  await page.goto(`/events/${eventId}/expenses`);
  await expect(page.getByText(`Flete ${suffix}`)).toBeVisible();
});
