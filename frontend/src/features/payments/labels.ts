import type { Payment } from "@/lib/api/types";
import { formatDay } from "@/lib/format/date";

export const KIND_LABELS: Record<Payment["kind"], { out: string; in: string }> = {
  DEPOSIT: { out: "Seña", in: "Anticipo" },
  BALANCE: { out: "Saldo", in: "Saldo" },
  OTHER: { out: "Pago", in: "Cobro" },
};

export const METHOD_LABELS: Record<NonNullable<Payment["method"]>, string> = {
  TRANSFER: "Transferencia",
  CASH: "Efectivo",
  CHECK: "Cheque",
  CARD: "Tarjeta",
  OTHER: "Otro",
};

export function kindLabel(payment: Pick<Payment, "kind" | "direction">): string {
  return KIND_LABELS[payment.kind][payment.direction === "IN" ? "in" : "out"];
}

/** "Pagado el 05/12/2026", "Vence el 10/12/2026", "Venció el 01/12/2026", "Anulado". */
export function paymentState(payment: Payment): { text: string; tone: "ok" | "due" | "late" | "void" } {
  const done = payment.direction === "IN" ? "Cobrado" : "Pagado";
  if (payment.voided_at) return { text: "Anulado", tone: "void" };
  if (payment.paid_on) return { text: `${done} el ${formatDay(payment.paid_on)}`, tone: "ok" };
  if (payment.overdue && payment.due_date) return { text: `Venció el ${formatDay(payment.due_date)}`, tone: "late" };
  return { text: payment.due_date ? `Vence el ${formatDay(payment.due_date)}` : "Sin fecha", tone: "due" };
}
