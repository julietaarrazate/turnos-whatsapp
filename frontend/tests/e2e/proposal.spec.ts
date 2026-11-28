import { expect, test } from "@playwright/test";

import { login } from "./helpers";

const H = { "X-Requested-With": "fetch" };

test("generar propuesta y verla como el cliente, sin datos internos", async ({ page, browser }, testInfo) => {
  const suffix = `${testInfo.project.name}-${Date.now()}`;
  await login(page);
  const supplierName = `Proveedor secreto ${suffix}`;
  const categories = await (await page.request.get("/api/v1/categories", { headers: H })).json();
  const units = await (await page.request.get("/api/v1/units", { headers: H })).json();
  const supplier = await (await page.request.post("/api/v1/suppliers", { headers: H, data: { name: supplierName } })).json();
  const product = await (
    await page.request.post("/api/v1/products", {
      headers: H,
      data: {
        name: `Pantalla ${suffix}`,
        description_client: "Pantalla LED 3×2 m con operador",
        category_id: categories.find((c: { name: string }) => c.name === "Técnica (audio y video)").id,
        unit_id: units.find((u: { code: string }) => u.code === "u").id,
      },
    })
  ).json();
  await page.request.post(`/api/v1/products/${product.id}/offers`, {
    headers: H,
    data: { supplier_id: supplier.id, cost: { amount: "12345.67" } },
  });

  await page.goto("/budgets/new");
  await page.getByLabel("Cliente").fill(`Cliente ${suffix}`);
  await page.getByLabel("Evento", { exact: true }).fill(`Lanzamiento ${suffix}`);
  await page.getByRole("button", { name: "Crear y armar el presupuesto" }).click();
  await page.getByRole("combobox", { name: "Agregar ítem" }).fill(`Pantalla ${suffix}`);
  await page.getByRole("option", { name: new RegExp(`^Pantalla ${suffix}`) }).click();
  await expect(page.getByRole("region", { name: "Totales" })).toContainText("$ 16.049,37");
  // Fee de gestión 5 % como en la planilla de la piloto: 802,47 sobre los ítems.
  await page.getByRole("button", { name: /Cálculo del precio/ }).click();
  await page.getByLabel("Fee de gestión").fill("5");
  await page.getByLabel("Fee de gestión").press("Enter");
  await expect(page.getByRole("region", { name: "Totales" })).toContainText("$ 16.851,84");
  await expect(page.getByRole("region", { name: "Totales" })).toContainText("fee de gestión (5 %): $ 802,47");

  await page.getByRole("button", { name: "Generar propuesta" }).click();
  const dialog = page.getByRole("dialog", { name: "Generar propuesta" });
  await dialog.getByLabel("Qué ve el cliente").selectOption("DETAILED");
  await dialog.getByLabel("Título (opcional)").fill(`Propuesta especial ${suffix}`);
  await dialog.getByLabel("Presentación (opcional)").fill("Gracias por pensar en nosotros.");
  await dialog.getByLabel("Forma de pago (opcional)").fill("50 % al confirmar");
  await dialog.getByLabel("Enviar por email a (opcional)").fill("cliente@example.com");
  // Vista previa: se abre el PDF en otra pestaña con lo que se está escribiendo, sin mandar nada.
  // (El navegador de prueba no muestra PDFs: se controla que se abra la pestaña y llegue el PDF.)
  const [previewTab, preview] = await Promise.all([
    page.context().waitForEvent("page"),
    page.waitForResponse((r) => r.url().includes("/proposals/preview")),
    dialog.getByRole("button", { name: "Vista previa" }).click(),
  ]);
  expect(preview.status()).toBe(200);
  expect(preview.headers()["content-type"]).toBe("application/pdf");
  await previewTab.close();
  await expect(dialog).toBeVisible();
  await expect(dialog.getByLabel("Presentación (opcional)")).toHaveValue("Gracias por pensar en nosotros.");
  await dialog.getByRole("button", { name: "Generar" }).click();
  const link = await page.getByLabel("Link de la propuesta").inputValue();
  expect(link).toContain("/p/");
  await expect(page.getByText("Se envió por email a cliente@example.com.")).toBeVisible();
  await expect(page.getByRole("region", { name: "Propuestas" })).toContainText("Enviada");
  await expect(page.getByText(/Versión 1 guardada/)).toBeVisible();

  // El cliente abre el link sin sesión.
  const client = await browser.newPage();
  await client.goto(link);
  await expect(client.getByRole("heading", { name: `Propuesta especial ${suffix}` })).toBeVisible();
  await expect(client.getByText("Gracias por pensar en nosotros.")).toBeVisible();
  await expect(client.getByText("Pantalla LED 3×2 m con operador")).toBeVisible();
  const total = client.getByRole("region", { name: "Total" });
  await expect(total).toContainText("Fee de gestión (5 %)");
  await expect(total).toContainText("$ 802,47");
  await expect(total).toContainText("$ 20.390,73");
  await expect(client.getByText("50 % al confirmar")).toBeVisible();
  const html = await client.content();
  expect(html).not.toContain(supplierName);
  expect(html).not.toContain("12.345,67");
  expect(html).not.toContain("12345.67");
  await expect(client.locator('meta[name="robots"]')).toHaveAttribute("content", /noindex/);
  // El mismo contenido en PDF.
  const [download] = await Promise.all([client.waitForEvent("download"), client.getByRole("link", { name: "Descargar PDF" }).click()]);
  expect(download.suggestedFilename()).toMatch(/^propuesta-\d+\.pdf$/);
  const pdf = await (await client.request.get(`${new URL(link).pathname.replace("/p/", "/api/v1/public/proposals/")}/pdf`)).body();
  expect(pdf.subarray(0, 4).toString()).toBe("%PDF");
  await client.close();

  // La productora ve que la abrieron.
  await page.reload();
  await expect(page.getByRole("region", { name: "Propuestas" })).toContainText("Vista");
  await expect(page.getByRole("link", { name: /PDF de la propuesta #\d+/ })).toBeVisible();
  // La misma propuesta en Word, para retocarla.
  const [word] = await Promise.all([page.waitForEvent("download"), page.getByRole("link", { name: /Word de la propuesta #\d+/ }).click()]);
  expect(word.suggestedFilename()).toMatch(/^propuesta-\d+\.docx$/);
  // Excel de la versión (la productora ve costos: es la dueña).
  const [excel] = await Promise.all([page.waitForEvent("download"), page.getByRole("link", { name: "Excel" }).click()]);
  expect(excel.suggestedFilename()).toMatch(/^presupuesto-\d+-v1\.xlsx$/);
});
