import type { Schemas } from "@/lib/api/types";
import { shiftDay } from "@/features/events/run-sheet";

type Calendar = Schemas["CalendarOut"];

export type Entry =
  | { kind: "setup" | "event" | "teardown"; key: string; eventId: string; title: string; client: string }
  | { kind: "task"; key: string; eventId: string; title: string; who: string | null; event: string }
  | { kind: "piece"; key: string; eventId: string; title: string; who: string | null; event: string };

/** Lunes de la semana de una fecha "YYYY-MM-DD". */
export function mondayOf(isoDate: string): string {
  const [y, m, d] = isoDate.split("-").map(Number);
  const weekday = (new Date(Date.UTC(y, m - 1, d)).getUTCDay() + 6) % 7; // lunes = 0
  return shiftDay(isoDate, -weekday);
}

/** Días que muestra la grilla de un mes ("YYYY-MM"): semanas completas de lunes a domingo. */
export function monthGrid(month: string): string[] {
  const [y, m] = month.split("-").map(Number);
  const first = `${month}-01`;
  const last = new Date(Date.UTC(y, m, 0)).toISOString().slice(0, 10);
  const days: string[] = [];
  for (let day = mondayOf(first); day <= last || days.length % 7 !== 0; day = shiftDay(day, 1)) days.push(day);
  return days;
}

export function shiftMonth(month: string, delta: number): string {
  const [y, m] = month.split("-").map(Number);
  return new Date(Date.UTC(y, m - 1 + delta, 1)).toISOString().slice(0, 7);
}

/** Qué pasa cada día: armado / evento / desarme de cada evento, y las tareas y piezas que vencen. */
export function entriesByDay(data: Calendar, days: string[]): Map<string, Entry[]> {
  const out = new Map<string, Entry[]>(days.map((d) => [d, []]));
  for (const e of data.events) {
    for (let day = e.setup_from; day <= e.teardown_to; day = shiftDay(day, 1)) {
      const list = out.get(day);
      if (!list) continue;
      const kind = day < e.start_date ? "setup" : day > e.end_date ? "teardown" : "event";
      list.push({ kind, key: `${e.id}-${day}`, eventId: e.id, title: `#${e.number} ${e.name}`, client: e.client_name });
    }
  }
  for (const t of data.tasks) {
    out.get(t.due_date)?.push({
      kind: "task",
      key: `t-${t.id}`,
      eventId: t.event_id,
      title: t.title,
      who: t.assignee_name,
      event: `#${t.event_number} ${t.event_name}`,
    });
  }
  for (const p of data.pieces) {
    out.get(p.due_date)?.push({
      kind: "piece",
      key: `p-${p.id}`,
      eventId: p.event_id,
      title: p.name,
      who: p.assignee_name,
      event: `#${p.event_number} ${p.event_name}`,
    });
  }
  return out;
}

/** Días en los que dos o más eventos ocupan al equipo a la vez (armado, evento o desarme). */
export function clashes(byDay: Map<string, Entry[]>): Set<string> {
  const out = new Set<string>();
  for (const [day, entries] of byDay) {
    const events = new Set(entries.filter((e) => e.kind === "setup" || e.kind === "event" || e.kind === "teardown").map((e) => e.eventId));
    if (events.size > 1) out.add(day);
  }
  return out;
}
