import { expect, test } from "@playwright/test";

import { login } from "./helpers";

test("anotar un pendiente urgente, tildarlo y que quede tachado", async ({ page }, testInfo) => {
  const title = `Llamar al catering ${testInfo.project.name}-${Date.now()}`;
  await login(page, "/my-work");
  await expect(page.getByRole("heading", { name: "Pendientes" })).toBeVisible();

  const form = page.getByRole("form", { name: "Anotar pendiente" });
  await form.getByLabel("Qué hay que hacer").fill(title);
  await form.getByRole("group", { name: "Para cuándo" }).getByRole("button", { name: "Hoy" }).click();
  await form.getByRole("group", { name: "Prioridad" }).getByRole("button", { name: "Urgente" }).click();
  await form.getByRole("button", { name: "Anotar" }).click();
  await expect(form.getByLabel("Qué hay que hacer")).toHaveValue("");

  const today = page.getByRole("region", { name: "Hoy" });
  await expect(today).toContainText(title);
  await expect(today).toContainText("Urgente");

  // Se tilda: pasa a "Hecho", tachado, y sigue así al recargar.
  await page.getByRole("button", { name: `Marcar hecho: ${title}` }).click();
  const done = page.getByRole("region", { name: "Hecho" });
  await expect(done).toContainText(title);
  await page.reload();
  await expect(page.getByRole("region", { name: "Hecho" })).toContainText(title);

  // Se puede borrar (lo anoté yo).
  await page.getByRole("region", { name: "Hecho" }).getByRole("button", { name: new RegExp(title) }).last().click();
  await page.getByRole("button", { name: "Borrar" }).click();
  await expect(page.getByText(title)).toHaveCount(0);
});
