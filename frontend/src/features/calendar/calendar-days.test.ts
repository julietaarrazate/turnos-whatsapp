import { describe, expect, it } from "vitest";

import type { Schemas } from "@/lib/api/types";

import { clashes, entriesByDay, mondayOf, monthGrid, shiftMonth } from "./calendar-days";

describe("monthGrid", () => {
  it("semanas completas de lunes a domingo", () => {
    const days = monthGrid("2026-12"); // 1/12/2026 es martes
    expect(days[0]).toBe("2026-11-30");
    expect(days.at(-1)).toBe("2027-01-03");
    expect(days.length % 7).toBe(0);
  });
  it("lunes de la semana", () => {
    expect(mondayOf("2026-11-29")).toBe("2026-11-23"); // domingo
    expect(mondayOf("2026-11-23")).toBe("2026-11-23");
  });
  it("cambia de año", () => {
    expect(shiftMonth("2026-12", 1)).toBe("2027-01");
    expect(shiftMonth("2026-01", -1)).toBe("2025-12");
  });
});

describe("entriesByDay", () => {
  const data = {
    events: [
      {
        id: "a",
        number: 1,
        name: "Expo",
        client_name: "X",
        status: "IN_PRODUCTION",
        setup_from: "2026-12-08",
        start_date: "2026-12-10",
        end_date: "2026-12-10",
        teardown_to: "2026-12-11",
      },
      {
        id: "b",
        number: 2,
        name: "Boda",
        client_name: "Y",
        status: "APPROVED",
        setup_from: "2026-12-11",
        start_date: "2026-12-11",
        end_date: "2026-12-11",
        teardown_to: "2026-12-11",
      },
    ],
    tasks: [{ id: "t", title: "Planos", due_date: "2026-12-09", assignee_name: "Leo", event_id: "a", event_number: 1, event_name: "Expo" }],
    pieces: [],
  } as unknown as Schemas["CalendarOut"];

  it("marca armado, evento y desarme y detecta los días que se pisan", () => {
    const days = monthGrid("2026-12");
    const byDay = entriesByDay(data, days);
    expect(byDay.get("2026-12-08")!.map((e) => e.kind)).toEqual(["setup"]);
    expect(byDay.get("2026-12-09")!.map((e) => e.kind)).toEqual(["setup", "task"]);
    expect(byDay.get("2026-12-10")!.map((e) => e.kind)).toEqual(["event"]);
    expect(byDay.get("2026-12-11")!.map((e) => e.kind)).toEqual(["teardown", "event"]);
    expect([...clashes(byDay)]).toEqual(["2026-12-11"]);
  });
});
