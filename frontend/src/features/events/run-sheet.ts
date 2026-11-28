import type { EventDetail, Schemas } from "@/lib/api/types";
import { formatDay } from "@/lib/format/date";
import { formatQuantity } from "@/lib/format/number";

type Production = Schemas["ProductionOut"];
type Piece = Schemas["PieceOut"];
type Venue = Schemas["EventVenueOut"];

/** Corre una fecha "YYYY-MM-DD" n días (sin pasar por la zona horaria). */
export function shiftDay(isoDate: string, days: number): string {
  const [y, m, d] = isoDate.split("-").map(Number);
  const date = new Date(Date.UTC(y, m - 1, d + days));
  return date.toISOString().slice(0, 10);
}

export interface RunSheetDates {
  setup: { from: string; to: string } | null; // armado
  event: { from: string; to: string } | null;
  teardown: { from: string; to: string } | null; // desarme
}

export function runSheetDates(event: Pick<EventDetail, "start_date" | "end_date" | "setup_days" | "teardown_days">): RunSheetDates {
  if (!event.start_date) return { setup: null, event: null, teardown: null };
  const end = event.end_date ?? event.start_date;
  return {
    setup: event.setup_days > 0 ? { from: shiftDay(event.start_date, -event.setup_days), to: shiftDay(event.start_date, -1) } : null,
    event: { from: event.start_date, to: end },
    teardown: event.teardown_days > 0 ? { from: shiftDay(end, 1), to: shiftDay(end, event.teardown_days) } : null,
  };
}

export function formatRange(range: { from: string; to: string }): string {
  return range.from === range.to ? formatDay(range.from) : `${formatDay(range.from)} al ${formatDay(range.to)}`;
}

/** Proveedores que cuentan para el día: los cancelados no van a la hoja de ruta. */
export function activeSuppliers(production: Production | undefined) {
  return (production?.suppliers ?? []).filter((s) => s.status !== "CANCELLED");
}

/** Piezas que todavía no llegaron al predio. */
export function piecesToBring(pieces: Piece[]): Piece[] {
  return pieces.filter((p) => p.status !== "MOUNTED");
}

/** La hoja de ruta como texto para mandar por WhatsApp (sin costos ni precios). */
export function runSheetText(input: {
  event: EventDetail;
  production?: Production;
  pieces?: Piece[];
  venue?: Venue;
}): string {
  const { event, production, pieces = [], venue } = input;
  const dates = runSheetDates(event);
  const sheet = venue?.sheet ?? null;
  const lines: string[] = [];
  lines.push(`*Hoja de ruta · #${event.number} ${event.name}*`);
  lines.push(`Cliente: ${event.client_name}`);
  if (event.responsible_name) lines.push(`Responsable: ${event.responsible_name}`);

  lines.push("", "*Fechas*");
  if (!dates.event) lines.push("Fecha a confirmar");
  if (dates.setup) lines.push(`Armado: ${formatRange(dates.setup)}`);
  if (dates.event) lines.push(`Evento: ${formatRange(dates.event)}`);
  if (dates.teardown) lines.push(`Desarme: ${formatRange(dates.teardown)}`);

  const place = [event.venue, event.city].filter(Boolean).join(", ");
  if (place || sheet) {
    lines.push("", "*Lugar*");
    if (place) lines.push(place);
    if (sheet?.address) lines.push(`Dirección: ${sheet.address}`);
    if (sheet?.maps_url) lines.push(`Mapa: ${sheet.maps_url}`);
    if (sheet?.load_in) lines.push(`Carga y accesos: ${sheet.load_in}`);
    if (sheet?.rules) lines.push(`Reglas del lugar: ${sheet.rules}`);
    if (sheet?.contacts) lines.push(`Contactos del lugar: ${sheet.contacts}`);
  }

  const suppliers = activeSuppliers(production);
  if (suppliers.length) {
    lines.push("", "*Proveedores*");
    for (const s of suppliers) {
      const contact = [s.contact_name, s.contact_phone].filter(Boolean).join(" ");
      lines.push(`• ${s.supplier_name ?? "Propio"}${contact ? ` — ${contact}` : ""}`);
      for (const item of s.items) lines.push(`   ${formatQuantity(item.quantity)} ${item.unit_code} ${item.name}`);
    }
  }

  const toBring = piecesToBring(pieces);
  if (toBring.length) {
    lines.push("", "*Piezas a llevar*");
    for (const p of toBring) lines.push(`• ${p.name}${p.assignee_name ? ` (${p.assignee_name})` : ""}`);
  }

  const tasks = (production?.tasks ?? []).filter((t) => t.status !== "DONE");
  if (tasks.length) {
    lines.push("", "*Pendientes*");
    for (const t of tasks) {
      const extra = [t.assignee_name, t.due_date ? formatDay(t.due_date) : null].filter(Boolean).join(", ");
      lines.push(`• ${t.title}${extra ? ` (${extra})` : ""}`);
    }
  }

  if (event.notes) lines.push("", "*Notas*", event.notes);
  return lines.join("\n");
}
