"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { FileCheck2, FileDown, MessageCircle } from "lucide-react";
import { useState } from "react";

import { Button, buttonClasses } from "@/components/ui/button";
import { TextField } from "@/components/ui/field";
import { Notice } from "@/components/ui/notice";
import { EVENTS_KEY } from "@/features/budgets/keys";
import { whatsappLink } from "@/features/events/supplier-message";
import { api, errorMessage, unwrap } from "@/lib/api/client";
import type { Schemas } from "@/lib/api/types";
import { cn } from "@/lib/cn";
import { formatDateTime, formatDay } from "@/lib/format/date";
import { formatMoney } from "@/lib/format/number";
import { parseDecimalAR } from "@/lib/parse/number";

import { orderText } from "./order-text";

type Supplier = Schemas["EventSupplierOut"];
type Order = Schemas["PurchaseOrderOut"];

export const ordersKey = (eventId: string) => [...EVENTS_KEY, "purchase-orders", eventId] as const;

/** Emitir la orden de compra de un proveedor de la lista de contratación. */
export function IssueOrder({ row, eventId }: { row: Supplier; eventId: string }) {
  const queryClient = useQueryClient();
  const [open, setOpen] = useState(false);
  const [total, setTotal] = useState("");
  const parsed = total ? parseDecimalAR(total) : null;
  const create = useMutation({
    mutationFn: async (body: Schemas["PurchaseOrderIn"]) =>
      unwrap(
        await api.POST("/api/v1/event-suppliers/{event_supplier_id}/purchase-orders", {
          params: { path: { event_supplier_id: row.id } },
          body,
        }),
      ),
    onSuccess: () => {
      setOpen(false);
      setTotal("");
      void queryClient.invalidateQueries({ queryKey: ordersKey(eventId) });
    },
  });
  if (!open) {
    return (
      <Button size="sm" variant="secondary" onClick={() => setOpen(true)}>
        <FileCheck2 className="size-4" aria-hidden /> Orden de compra
      </Button>
    );
  }
  return (
    <form
      aria-label={`Orden de compra para ${row.supplier_name ?? ""}`}
      className="grid w-full gap-3 rounded-xl border border-line bg-subtle/40 p-3 sm:grid-cols-2"
      onSubmit={(e) => {
        e.preventDefault();
        const form = new FormData(e.currentTarget);
        const text = (name: string) => String(form.get(name) ?? "").trim();
        const body: Schemas["PurchaseOrderIn"] = { notes: text("notes") || null };
        if (parsed) body.total = parsed;
        if (text("delivery_date")) body.delivery_date = text("delivery_date");
        if (text("delivery_place")) body.delivery_place = text("delivery_place");
        if (text("payment_terms")) body.payment_terms = text("payment_terms");
        create.mutate(body);
      }}
    >
      <p className="text-sm text-ink-muted sm:col-span-2">
        Lleva los ítems de la lista. Lo que dejes vacío se completa solo: entrega el primer día de armado en el lugar del evento y el total
        presupuestado{row.budgeted_cost ? ` (${formatMoney(row.budgeted_cost)})` : ""}.
      </p>
      <TextField
        label="Total acordado (opcional)"
        name="total"
        inputMode="decimal"
        value={total}
        onChange={(e) => setTotal(e.target.value)}
        error={total && !parsed ? "Revisá el monto (ej.: 150.000,50)" : undefined}
      />
      <TextField label="Fecha de entrega (opcional)" name="delivery_date" type="date" />
      <TextField label="Lugar de entrega (opcional)" name="delivery_place" maxLength={300} />
      <TextField label="Condición de pago (opcional)" name="payment_terms" maxLength={200} defaultValue={row.payment_terms ?? ""} />
      <TextField label="Nota (opcional)" name="notes" maxLength={2000} className="sm:col-span-2" />
      {create.isError ? (
        <div className="sm:col-span-2">
          <Notice tone="error">{errorMessage(create.error)}</Notice>
        </div>
      ) : null}
      <div className="flex gap-2 sm:col-span-2">
        <Button type="submit" loading={create.isPending} disabled={Boolean(total) && !parsed}>
          Emitir orden
        </Button>
        <Button type="button" variant="ghost" onClick={() => setOpen(false)}>
          Cancelar
        </Button>
      </div>
    </form>
  );
}

function OrderRow({ order, organization, editable, eventId }: { order: Order; organization: string; editable: boolean; eventId: string }) {
  const queryClient = useQueryClient();
  const cancel = useMutation({
    mutationFn: async () => {
      const reason = window.prompt("¿Por qué la anulás? (queda registrado)");
      if (!reason?.trim()) return null;
      return unwrap(await api.POST("/api/v1/purchase-orders/{order_id}/cancel", { params: { path: { order_id: order.id } }, body: { reason } }));
    },
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ordersKey(eventId) }),
  });
  const cancelled = order.cancelled_at !== null;
  return (
    <li className={cn("flex flex-wrap items-center gap-x-3 gap-y-2 px-4 py-3", cancelled && "opacity-60")}>
      <div className="min-w-0 flex-1">
        <p className={cn("font-medium", cancelled && "line-through")}>
          OC Nº {order.number} · {order.supplier_name} · <span className="tabular-nums">{formatMoney(order.total)}</span>
        </p>
        <p className="text-sm text-ink-muted">
          {cancelled
            ? `Anulada · ${order.cancel_reason ?? ""}`
            : [
                order.delivery_date ? `Entrega ${formatDay(order.delivery_date)}` : null,
                order.delivery_place,
                `Emitida ${formatDateTime(order.created_at)} por ${order.created_by_name}`,
              ]
                .filter(Boolean)
                .join(" · ")}
        </p>
      </div>
      {!cancelled ? (
        <div className="flex gap-2">
          <a href={`/api/v1/purchase-orders/${order.id}/pdf`} target="_blank" rel="noopener noreferrer" className={buttonClasses("ghost", "sm")}>
            <FileDown className="size-4" aria-hidden /> PDF
          </a>
          <a
            href={whatsappLink(orderText(order, organization), order.contact_phone)}
            target="_blank"
            rel="noopener noreferrer"
            className={buttonClasses("secondary", "sm")}
          >
            <MessageCircle className="size-4" aria-hidden /> Mandar
          </a>
          {editable ? (
            <Button size="sm" variant="ghost" loading={cancel.isPending} onClick={() => cancel.mutate()}>
              Anular
            </Button>
          ) : null}
        </div>
      ) : null}
      {cancel.isError ? (
        <div className="w-full">
          <Notice tone="error">{errorMessage(cancel.error)}</Notice>
        </div>
      ) : null}
    </li>
  );
}

/** Órdenes de compra emitidas en el evento. */
export function PurchaseOrders({ eventId, organization, editable }: { eventId: string; organization: string; editable: boolean }) {
  const orders = useQuery({
    queryKey: ordersKey(eventId),
    queryFn: async () => unwrap(await api.GET("/api/v1/events/{event_id}/purchase-orders", { params: { path: { event_id: eventId } } })),
  });
  if (!orders.data?.length) return orders.isError ? <Notice tone="error">{errorMessage(orders.error)}</Notice> : null;
  return (
    <section aria-label="Órdenes de compra" className="rounded-xl border border-line bg-surface">
      <h2 className="border-b border-line px-4 py-3 font-semibold">Órdenes de compra</h2>
      <ul className="divide-y divide-line">
        {orders.data.map((o) => (
          <OrderRow key={o.id} order={o} organization={organization} editable={editable} eventId={eventId} />
        ))}
      </ul>
    </section>
  );
}
