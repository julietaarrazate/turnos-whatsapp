import { describe, expect, it } from "vitest";

import type { Payment } from "@/lib/api/types";

import { kindLabel, paymentState } from "./labels";

const base = {
  id: "p",
  event_id: "e",
  direction: "OUT",
  supplier_id: null,
  supplier_name: null,
  kind: "DEPOSIT",
  description: null,
  amount: "100.00",
  currency: "ARS",
  fx_rate: "1",
  amount_base: "100.00",
  due_date: "2026-12-10",
  paid_on: null,
  method: null,
  overdue: false,
  voided_at: null,
  void_reason: null,
} as Payment;

describe("payment labels", () => {
  it("seña al proveedor, anticipo del cliente", () => {
    expect(kindLabel(base)).toBe("Seña");
    expect(kindLabel({ ...base, direction: "IN" })).toBe("Anticipo");
  });
  it("estado según fechas", () => {
    expect(paymentState(base)).toEqual({ text: "Vence el 10/12/2026", tone: "due" });
    expect(paymentState({ ...base, overdue: true })).toEqual({ text: "Venció el 10/12/2026", tone: "late" });
    expect(paymentState({ ...base, direction: "IN", paid_on: "2026-12-01" }).text).toBe("Cobrado el 01/12/2026");
    expect(paymentState({ ...base, voided_at: "2026-12-01T10:00:00Z" }).tone).toBe("void");
  });
});
