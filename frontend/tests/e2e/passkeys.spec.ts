import { expect, test } from "@playwright/test";

import { H, login, logout } from "./helpers";

/** Huella simulada: Chromium trae un "autenticador virtual" que hace de lector de huellas. */
test("activar la huella y después entrar sin email ni contraseña", async ({ page, context }) => {
  const cdp = await context.newCDPSession(page);
  await cdp.send("WebAuthn.enable");
  await cdp.send("WebAuthn.addVirtualAuthenticator", {
    options: {
      protocol: "ctap2",
      transport: "internal",
      hasResidentKey: true,
      hasUserVerification: true,
      isUserVerified: true,
      automaticPresenceSimulation: true,
    },
  });

  await login(page);
  const offer = page.getByRole("region", { name: "Entrar más rápido" });
  await expect(offer).toBeVisible();
  await offer.getByRole("button", { name: "Activar" }).click();
  await expect(page.getByText("Listo: la próxima vez entrás con tu huella o cara.")).toBeVisible();

  await logout(page);

  await page.getByRole("button", { name: "Entrar con huella o cara" }).click();
  await expect(page).not.toHaveURL(/\/login/);
  await expect(page.getByRole("button", { name: /^(Cerrar sesión|Abrir menú)$/ }).first()).toBeVisible();
  // Ya activada: el aviso no vuelve a aparecer.
  await expect(page.getByRole("region", { name: "Entrar más rápido" })).toHaveCount(0);

  // Con el bloqueo activado, la huella destraba sola al volver (sin pedir cuál llave usar).
  await page.request.put("/api/v1/auth/pin", { headers: H, data: { pin: "2580" } });
  await page.evaluate(() => sessionStorage.setItem("handie-locked", "1"));
  await page.reload();
  await expect(page.getByRole("dialog", { name: "Handie está bloqueada" })).toHaveCount(0);
  await expect(page.getByRole("button", { name: /^(Cerrar sesión|Abrir menú)$/ }).first()).toBeVisible();
  await page.request.delete("/api/v1/auth/pin", { headers: H });

  // En "Mi cuenta" se ve el dispositivo y se puede quitar.
  await page.goto("/settings/account");
  const remove = page.getByRole("button", { name: /^Quitar / });
  await expect(remove.first()).toBeVisible();
  const before = await remove.count();
  page.once("dialog", (dialog) => void dialog.accept());
  await remove.last().click();
  await expect(remove).toHaveCount(before - 1);
});
