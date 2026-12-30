import { expect, test } from "@playwright/test";

import { PRODUCTION, login } from "./helpers";

const JPEG = Buffer.concat([Buffer.from([0xff, 0xd8, 0xff, 0xe0]), Buffer.alloc(64)]);

test("charlar en el chat del equipo, mencionar a alguien y pasar un mensaje a Pendientes", async ({ page, browser, baseURL }, testInfo) => {
  const text = `Mañana cargamos a las 8 ${testInfo.project.name}-${Date.now()}`;
  await login(page, "/chat");
  await expect(page.getByRole("heading", { name: "Chat" })).toBeVisible();
  await page.getByRole("navigation", { name: "Chats" }).getByRole("link", { name: /Equipo/ }).click();
  await expect(page).toHaveURL(/canal=general/);

  // Mención: al escribir @ aparecen las personas; se elige una y queda resaltada.
  const composer = page.getByRole("form", { name: "Escribir mensaje" });
  // Todo el chat entra en la pantalla (en el teléfono el botón Enviar quedaba cortado).
  const send = composer.getByRole("button", { name: "Enviar" });
  await expect(send).toBeInViewport({ ratio: 1 });
  const box = await page.getByRole("region", { name: "Chat" }).boundingBox();
  expect(box!.x + box!.width).toBeLessThanOrEqual(page.viewportSize()!.width);
  await composer.getByLabel("Mensaje").fill(`${text} @Produc`);
  await page.getByRole("listbox", { name: "Mencionar a" }).getByRole("option", { name: "Production Demo" }).click();
  await expect(composer.getByLabel("Mensaje")).toHaveValue(`${text} @Production Demo `);
  await composer.getByRole("button", { name: "Enviar" }).click();
  const mine = page.getByRole("region", { name: "Chat" }).getByRole("button", { name: new RegExp(text) });
  await expect(mine).toBeVisible();
  await expect(mine.locator("strong")).toHaveText("@Production Demo");

  // Producción lo ve como sin leer, con la marca de que la mencionaron.
  const { viewport, userAgent, isMobile, hasTouch } = testInfo.project.use;
  const context = await browser.newContext({ baseURL, viewport, userAgent, isMobile, hasTouch });
  const other = await context.newPage();
  await login(other, "/chat", PRODUCTION);
  await expect(other.getByRole("navigation", { name: "Chats" }).getByLabel(/sin leer, te mencionaron/)).toBeVisible();
  await other.getByRole("navigation", { name: "Chats" }).getByRole("link", { name: /Equipo/ }).click();
  await expect(other.getByRole("region", { name: "Chat" })).toContainText(text);
  await context.close();

  // Un toque en el mensaje: "A pendientes" y queda anotado.
  await mine.click();
  await page.getByRole("button", { name: "A pendientes" }).click();
  await expect(page.getByText("Anotado en Pendientes")).toBeVisible();
  await page.goto("/my-work");
  await expect(page.getByRole("main")).toContainText(text);

  // Una foto sola, sin texto: se ve en la charla y la lista dice "📷 Foto".
  await page.goto("/chat?canal=general");
  await page.getByLabel("Elegir foto").setInputFiles({ name: "stand.jpg", mimeType: "image/jpeg", buffer: JPEG });
  await expect(page.getByAltText("Foto para mandar")).toBeVisible();
  await page.getByRole("button", { name: "Enviar" }).click();
  await expect(page.getByAltText("Foto para mandar")).toHaveCount(0);
  const photo = page.getByRole("region", { name: "Chat" }).getByRole("img", { name: /^Foto de / }).last();
  await expect(photo).toBeVisible();
  const src = await photo.getAttribute("src");
  const served = await page.request.get(src!, { headers: { "X-Requested-With": "fetch" } });
  expect(served.headers()["content-type"]).toBe("image/jpeg");
});
