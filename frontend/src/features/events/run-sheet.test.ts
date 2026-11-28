import { describe, expect, it } from "vitest";

import type { EventDetail, Schemas } from "@/lib/api/types";

import { runSheetDates, runSheetText, shiftDay } from "./run-sheet";

const event = {
  id: "e1",
  number: 12,
  name: "Lanzamiento",
  client_id: "c1",
  client_name: "Marca SA",
  start_date: "2026-12-10",
  end_date: "2026-12-11",
  event_days: 2,
  city: "CABA",
  status: "IN_PRODUCTION",
  responsible_name: "Ana",
  setup_days: 2,
  teardown_days: 1,
  venue: "La Rural",
  responsible_user_id: null,
  lost_reason: null,
  cancel_reason: null,
  notes: "Llevar alargues",
  accepted_budget_version_id: null,
  history: [],
} as unknown as EventDetail;

describe("shiftDay", () => {
  it("cruza meses y años sin correrse por zona horaria", () => {
    expect(shiftDay("2026-12-31", 1)).toBe("2027-01-01");
    expect(shiftDay("2026-03-01", -1)).toBe("2026-02-28");
  });
});

describe("runSheetDates", () => {
  it("armado antes, desarme después", () => {
    expect(runSheetDates(event)).toEqual({
      setup: { from: "2026-12-08", to: "2026-12-09" },
      event: { from: "2026-12-10", to: "2026-12-11" },
      teardown: { from: "2026-12-12", to: "2026-12-12" },
    });
  });
  it("sin fecha: todo a confirmar", () => {
    expect(runSheetDates({ ...event, start_date: null }).event).toBeNull();
  });
});

describe("runSheetText", () => {
  it("arma el mensaje sin costos y sin proveedores cancelados", () => {
    const production = {
      started: true,
      budgeted_cost: "1000.00",
      tasks: [
        { id: "t1", title: "Retirar llaves", status: "TODO", assignee_user_id: null, assignee_name: "Leo", due_date: "2026-12-07" },
        { id: "t2", title: "Hecha", status: "DONE", assignee_user_id: null, assignee_name: null, due_date: null },
      ],
      suppliers: [
        {
          id: "s1",
          supplier_id: "x",
          supplier_name: "Sonido Sur",
          contact_name: "Pepe",
          contact_phone: "11 5555-0000",
          status: "CONFIRMED",
          budgeted_cost: "999.00",
          items: [{ line_key: "l1", name: "Parlante", quantity: "4.000", unit_code: "u", days: 1, cost_total: "888.00" }],
          notes: null,
          invoice_number: null,
          payment_terms: null,
          confirmed_at: null,
          paid_at: null,
        },
        {
          id: "s2",
          supplier_id: "y",
          supplier_name: "Cancelado SRL",
          contact_name: null,
          contact_phone: null,
          status: "CANCELLED",
          budgeted_cost: null,
          items: [],
          notes: null,
          invoice_number: null,
          payment_terms: null,
          confirmed_at: null,
          paid_at: null,
        },
      ],
    } as unknown as Schemas["ProductionOut"];
    const text = runSheetText({ event, production });
    expect(text).toContain("*Hoja de ruta · #12 Lanzamiento*");
    expect(text).toContain("Armado: 08/12/2026 al 09/12/2026");
    expect(text).toContain("Desarme: 12/12/2026");
    expect(text).toContain("• Sonido Sur — Pepe 11 5555-0000");
    expect(text).toContain("4 u Parlante");
    expect(text).toContain("• Retirar llaves (Leo, 07/12/2026)");
    expect(text).not.toContain("Hecha");
    expect(text).not.toContain("Cancelado SRL");
    expect(text).not.toMatch(/999|888|1000/);
    expect(text).toContain("Llevar alargues");
  });
});
