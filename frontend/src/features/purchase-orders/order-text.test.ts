import { describe, expect, it } from "vitest";

import type { Schemas } from "@/lib/api/types";

import { orderText } from "./order-text";

describe("orderText", () => {
  it("arma el pedido con número, ítems, total, entrega y condición", () => {
    const order = {
      id: "o",
      event_id: "e",
      event_supplier_id: "s",
      number: 7,
      supplier_name: "Sonido Sur",
      contact_name: "Pepe",
      contact_phone: "11 5555-0000",
      event_number: 12,
      event_name: "Lanzamiento",
      items: [{ name: "Parlante", quantity: "4.000", unit_code: "u", days: 2, cost_total: "800.00" }],
      total: "1500.50",
      delivery_date: "2026-12-09",
      delivery_place: "La Rural, CABA",
      payment_terms: "50% seña",
      notes: null,
      created_at: "2026-11-28T10:00:00Z",
      created_by_name: "Ana",
      cancelled_at: null,
      cancel_reason: null,
    } as Schemas["PurchaseOrderOut"];
    const text = orderText(order, "Enne Studio");
    expect(text).toContain("*Orden de compra Nº 7* · Enne Studio");
    expect(text).toContain("• 4 u Parlante × 2 días");
    expect(text).toContain("Total acordado: $ 1.500,50");
    expect(text).toContain("Entrega: 09/12/2026");
    expect(text).toContain("Condición de pago: 50% seña");
  });
});
