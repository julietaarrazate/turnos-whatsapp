import { QueryClient } from "@tanstack/react-query";
import { describe, expect, it } from "vitest";

import { persistable, snapshot, withoutMoney } from "./persist";

describe("persist", () => {
  it("solo guarda las consultas de la lista", () => {
    expect(persistable(["events", "production", "1"])).toBe(true);
    expect(persistable(["auth", "me"])).toBe(true);
    expect(persistable(["events", "expenses", "1"])).toBe(false);
    expect(persistable(["events", "payments", "1"])).toBe(false);
    expect(persistable(["budgets", "detail", "1"])).toBe(false);
  });

  it("borra la plata en cualquier nivel", () => {
    expect(
      withoutMoney({ budgeted_cost: "10.00", suppliers: [{ name: "X", items: [{ name: "Parlante", cost_total: "5.00" }] }] }),
    ).toEqual({ budgeted_cost: null, suppliers: [{ name: "X", items: [{ name: "Parlante", cost_total: null }] }] });
  });

  it("la foto no lleva costos ni consultas fuera de la lista", () => {
    const client = new QueryClient();
    client.setQueryData(["events", "production", "1"], { budgeted_cost: "999.00", tasks: [] });
    client.setQueryData(["events", "expenses", "1"], { actual_total: "5.00" });
    const state = snapshot(client);
    expect(state.queries.map((q) => q.queryKey)).toEqual([["events", "production", "1"]]);
    expect(JSON.stringify(state)).not.toContain("999");
  });
});
