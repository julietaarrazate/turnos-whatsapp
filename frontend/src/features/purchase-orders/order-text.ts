import type { Schemas } from "@/lib/api/types";
import { formatDay } from "@/lib/format/date";
import { formatMoney, formatQuantity } from "@/lib/format/number";

type Order = Schemas["PurchaseOrderOut"];

/** La orden de compra como mensaje de WhatsApp para el proveedor. */
export function orderText(order: Order, organization: string): string {
  const lines = [
    `*Orden de compra Nº ${order.number}* · ${organization}`,
    `Evento: #${order.event_number} ${order.event_name}`,
    `Proveedor: ${order.supplier_name}`,
    "",
    ...order.items.map(
      (i) => `• ${formatQuantity(i.quantity)} ${i.unit_code} ${i.name}${i.days > 1 ? ` × ${i.days} días` : ""}`,
    ),
    "",
    `Total acordado: ${formatMoney(order.total)}`,
  ];
  if (order.delivery_date) lines.push(`Entrega: ${formatDay(order.delivery_date)}`);
  if (order.delivery_place) lines.push(`Lugar: ${order.delivery_place}`);
  if (order.payment_terms) lines.push(`Condición de pago: ${order.payment_terms}`);
  if (order.notes) lines.push("", order.notes);
  lines.push("", "Por favor confirmanos la recepción. ¡Gracias!");
  return lines.join("\n");
}
