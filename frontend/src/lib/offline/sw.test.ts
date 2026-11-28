import { readFileSync } from "node:fs";
import { join } from "node:path";
import { createContext, runInContext } from "node:vm";

import { describe, expect, it } from "vitest";

/** El service worker se prueba cargándolo en un contexto aislado (sin navegador). */
function loadWorker(): { templatePath: (p: string) => string } {
  const context = createContext({ self: { addEventListener: () => {} }, URL, Response });
  runInContext(readFileSync(join(process.cwd(), "public/sw.js"), "utf8"), context);
  return context as unknown as { templatePath: (p: string) => string };
}

describe("service worker: plantillas de pantallas con ID", () => {
  const { templatePath } = loadWorker();
  it.each([
    ["/events/0192abc", "/events/_"],
    ["/events/0192abc/run-sheet", "/events/_/run-sheet"],
    ["/events/0192abc/payments", "/events/_/payments"],
    ["/events/0192abc/pieces/77", "/events/_/pieces/_"],
    ["/budgets/9/compare", "/budgets/_/compare"],
    ["/budgets/new", "/budgets/new"],
    ["/catalog/import", "/catalog/import"],
    ["/catalog/15", "/catalog/_"],
    ["/suppliers/4", "/suppliers/_"],
    ["/calendar", "/calendar"],
  ])("%s → %s", (path, template) => {
    expect(templatePath(path)).toBe(template);
  });
});
