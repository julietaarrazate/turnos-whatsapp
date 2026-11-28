"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Check, FileDown, Plus, Trash2, Undo2 } from "lucide-react";
import { useState } from "react";

import { Button, buttonClasses } from "@/components/ui/button";
import { SelectField, TextField } from "@/components/ui/field";
import { Notice } from "@/components/ui/notice";
import { EVENTS_KEY } from "@/features/budgets/keys";
import { api, errorMessage, unwrap } from "@/lib/api/client";
import type { EventPayments, Payment, Schemas } from "@/lib/api/types";
import { cn } from "@/lib/cn";
import { todayInArgentina } from "@/lib/format/date";
import { formatMoney } from "@/lib/format/number";
import { parseDecimalAR } from "@/lib/parse/number";

import { KIND_LABELS, METHOD_LABELS, kindLabel, paymentState } from "./labels";

export const paymentsKey = (eventId: string) => [...EVENTS_KEY, "payments", eventId] as const;

type Direction = Payment["direction"];

function newKey(): string {
  return crypto.randomUUID();
}

function useSetPayments(eventId: string) {
  const queryClient = useQueryClient();
  return (data: EventPayments) => {
    queryClient.setQueryData(paymentsKey(eventId), data);
    void queryClient.invalidateQueries({ queryKey: ["payments", "due"] });
  };
}

function Amount({ label, value, tone }: { label: string; value: string; tone?: "danger" | "success" }) {
  return (
    <div className="rounded-xl border border-line bg-surface p-3">
      <p className="text-xs text-ink-muted">{label}</p>
      <p className={cn("mt-0.5 text-lg font-semibold tabular-nums", tone === "danger" && "text-danger", tone === "success" && "text-success")}>
        {formatMoney(value)}
      </p>
    </div>
  );
}

function PaymentRow({ payment, eventId, editable }: { payment: Payment; eventId: string; editable: boolean }) {
  const setData = useSetPayments(eventId);
  const state = paymentState(payment);
  const action = useMutation({
    mutationFn: async (kind: "paid" | "delete" | "void") => {
      const params = { path: { payment_id: payment.id } };
      if (kind === "paid") {
        return unwrap(await api.PATCH("/api/v1/payments/{payment_id}", { params, body: { paid_on: todayInArgentina() } }));
      }
      if (kind === "delete") return unwrap(await api.DELETE("/api/v1/payments/{payment_id}", { params }));
      const reason = window.prompt("¿Por qué lo anulás? (queda registrado)");
      if (!reason?.trim()) return null;
      return unwrap(await api.POST("/api/v1/payments/{payment_id}/void", { params, body: { reason } }));
    },
    onSuccess: (data) => {
      if (data) setData(data);
    },
  });
  const done = payment.direction === "IN" ? "Cobrado" : "Pagado";
  return (
    <li className={cn("flex flex-wrap items-center gap-x-3 gap-y-1 py-2", payment.voided_at && "opacity-60")}>
      <div className="min-w-0 flex-1">
        <p className={cn("font-medium tabular-nums", payment.voided_at && "line-through")}>
          {kindLabel(payment)} · {formatMoney(payment.amount, payment.currency)}
          {payment.currency !== "ARS" ? <span className="text-sm text-ink-muted"> ({formatMoney(payment.amount_base)})</span> : null}
        </p>
        <p
          className={cn(
            "text-sm",
            state.tone === "late" ? "font-semibold text-danger" : state.tone === "ok" ? "text-success" : "text-ink-muted",
          )}
        >
          {state.text}
          {payment.method ? ` · ${METHOD_LABELS[payment.method]}` : ""}
          {payment.description ? ` · ${payment.description}` : ""}
          {payment.void_reason ? ` · ${payment.void_reason}` : ""}
        </p>
      </div>
      {payment.direction === "IN" && payment.paid_on && !payment.voided_at ? (
        <a
          href={`/api/v1/payments/${payment.id}/receipt`}
          target="_blank"
          rel="noopener noreferrer"
          className={buttonClasses("ghost", "sm")}
          aria-label={`Constancia de ${kindLabel(payment)}`}
        >
          <FileDown className="size-4" aria-hidden /> Constancia
        </a>
      ) : null}
      {editable && !payment.voided_at ? (
        <div className="flex gap-1">
          {payment.paid_on ? (
            <Button size="sm" variant="ghost" loading={action.isPending} onClick={() => action.mutate("void")} aria-label={`Anular ${kindLabel(payment)}`}>
              <Undo2 className="size-4" aria-hidden /> Anular
            </Button>
          ) : (
            <>
              <Button size="sm" variant="secondary" loading={action.isPending} onClick={() => action.mutate("paid")}>
                <Check className="size-4" aria-hidden /> {done} hoy
              </Button>
              <Button
                size="sm"
                variant="ghost"
                aria-label={`Borrar ${kindLabel(payment)}`}
                disabled={action.isPending}
                onClick={() => {
                  if (window.confirm("¿Borrar este pago programado?")) action.mutate("delete");
                }}
              >
                <Trash2 className="size-4" aria-hidden />
              </Button>
            </>
          )}
        </div>
      ) : null}
      {action.isError ? (
        <div className="w-full">
          <Notice tone="error">{errorMessage(action.error)}</Notice>
        </div>
      ) : null}
    </li>
  );
}

function PaymentForm({
  eventId,
  direction,
  supplierId,
  onDone,
}: {
  eventId: string;
  direction: Direction;
  supplierId: string | null;
  onDone: () => void;
}) {
  const setData = useSetPayments(eventId);
  const [key] = useState(newKey);
  const [amount, setAmount] = useState("");
  const [currency, setCurrency] = useState<"ARS" | "USD">("ARS");
  const [alreadyDone, setAlreadyDone] = useState(false);
  const parsed = parseDecimalAR(amount);
  const create = useMutation({
    mutationFn: async (body: Schemas["PaymentIn"]) =>
      unwrap(
        await api.POST("/api/v1/events/{event_id}/payments", {
          params: { path: { event_id: eventId }, header: { "Idempotency-Key": key } },
          body,
        }),
      ),
    onSuccess: (data) => {
      setData(data);
      onDone();
    },
  });
  const done = direction === "IN" ? "Ya lo cobré" : "Ya lo pagué";

  return (
    <form
      aria-label={direction === "IN" ? "Nuevo cobro" : "Nuevo pago"}
      className="mt-2 grid gap-3 rounded-xl border border-line bg-subtle/40 p-3 sm:grid-cols-2"
      onSubmit={(e) => {
        e.preventDefault();
        if (!parsed) return;
        const form = new FormData(e.currentTarget);
        const date = String(form.get("date") || "") || todayInArgentina();
        const fx = currency === "USD" ? parseDecimalAR(String(form.get("fx_rate") ?? "")) : null;
        create.mutate({
          direction,
          supplier_id: supplierId,
          kind: String(form.get("kind")) as Payment["kind"],
          description: String(form.get("description") ?? "").trim() || null,
          amount: parsed,
          currency,
          fx_rate: fx,
          due_date: alreadyDone ? null : date,
          paid_on: alreadyDone ? date : null,
          method: alreadyDone ? ((String(form.get("method") || "") || null) as Payment["method"]) : null,
        });
      }}
    >
      <SelectField
        label="Tipo"
        name="kind"
        defaultValue="DEPOSIT"
        options={(["DEPOSIT", "BALANCE", "OTHER"] as const).map((k) => ({
          value: k,
          label: KIND_LABELS[k][direction === "IN" ? "in" : "out"],
        }))}
      />
      <TextField
        label="Monto"
        name="amount"
        inputMode="decimal"
        required
        value={amount}
        onChange={(e) => setAmount(e.target.value)}
        error={amount && !parsed ? "Revisá el monto (ej.: 150.000,50)" : undefined}
      />
      <SelectField
        label="Moneda"
        name="currency"
        value={currency}
        onChange={(e) => setCurrency(e.target.value as "ARS" | "USD")}
        options={[
          { value: "ARS", label: "Pesos" },
          { value: "USD", label: "Dólares" },
        ]}
      />
      {currency === "USD" ? (
        <TextField label="Tipo de cambio" name="fx_rate" inputMode="decimal" hint="Vacío: el último cargado en Configuración." />
      ) : null}
      <label className="flex items-center gap-2 text-sm sm:col-span-2">
        <input type="checkbox" checked={alreadyDone} onChange={(e) => setAlreadyDone(e.target.checked)} className="size-4" />
        {done}
      </label>
      <TextField
        label={alreadyDone ? (direction === "IN" ? "Fecha de cobro" : "Fecha de pago") : "Vence el"}
        name="date"
        type="date"
        defaultValue={todayInArgentina()}
        required
      />
      {alreadyDone ? (
        <SelectField
          label="Medio"
          name="method"
          defaultValue="TRANSFER"
          options={Object.entries(METHOD_LABELS).map(([value, label]) => ({ value, label }))}
        />
      ) : null}
      <TextField label="Nota (opcional)" name="description" maxLength={200} className="sm:col-span-2" />
      {create.isError ? (
        <div className="sm:col-span-2">
          <Notice tone="error">{errorMessage(create.error)}</Notice>
        </div>
      ) : null}
      <div className="flex gap-2 sm:col-span-2">
        <Button type="submit" loading={create.isPending} disabled={!parsed}>
          Guardar
        </Button>
        <Button type="button" variant="ghost" onClick={onDone}>
          Cancelar
        </Button>
      </div>
    </form>
  );
}

function Account({
  title,
  subtitle,
  payments,
  eventId,
  direction,
  supplierId,
  editable,
}: {
  title: string;
  subtitle: string;
  payments: Payment[];
  eventId: string;
  direction: Direction;
  supplierId: string | null;
  editable: boolean;
}) {
  const [adding, setAdding] = useState(false);
  return (
    <article className="rounded-xl border border-line bg-surface p-4">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <h3 className="font-semibold">{title}</h3>
          <p className="text-sm text-ink-muted tabular-nums">{subtitle}</p>
        </div>
        {editable && !adding ? (
          <Button size="sm" variant="secondary" onClick={() => setAdding(true)}>
            <Plus className="size-4" aria-hidden /> {direction === "IN" ? "Cobro" : "Pago"}
          </Button>
        ) : null}
      </div>
      {payments.length ? (
        <ul className="mt-1 divide-y divide-line">
          {payments.map((p) => (
            <PaymentRow key={p.id} payment={p} eventId={eventId} editable={editable} />
          ))}
        </ul>
      ) : null}
      {adding ? <PaymentForm eventId={eventId} direction={direction} supplierId={supplierId} onDone={() => setAdding(false)} /> : null}
    </article>
  );
}

/** Pestaña Pagos y cobros: señas, saldos y vencimientos de cada proveedor y del cliente. */
export function EventPaymentsView({ id }: { id: string }) {
  const payments = useQuery({
    queryKey: paymentsKey(id),
    queryFn: async () => unwrap(await api.GET("/api/v1/events/{event_id}/payments", { params: { path: { event_id: id } } })),
  });
  if (payments.isPending) return <p className="text-sm text-ink-muted">Cargando…</p>;
  if (payments.isError) return <Notice tone="error">{errorMessage(payments.error)}</Notice>;
  const data = payments.data;
  const client = data.client;

  return (
    <div className="flex flex-col gap-5">
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
        {client ? (
          <>
            <Amount label="Cobrado" value={client.collected} tone="success" />
            <Amount label="Falta cobrar" value={client.pending} />
          </>
        ) : null}
        <Amount label="Pagado a proveedores" value={data.paid_out} />
        <Amount label="Falta pagar" value={data.pending_out} />
        {data.cash !== null ? (
          <Amount label="Caja del evento (cobrado − pagado)" value={data.cash} tone={data.cash.startsWith("-") ? "danger" : "success"} />
        ) : null}
      </div>

      {client ? (
        <section>
          <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
            <h2 className="font-semibold">Cobros al cliente</h2>
            <div className="flex flex-wrap gap-1">
              <a href={`/api/v1/events/${id}/statement`} target="_blank" rel="noopener noreferrer" className={buttonClasses("ghost", "sm")}>
                <FileDown className="size-4" aria-hidden /> Resumen de cuenta
              </a>
              {client.sale_net !== null ? (
                <a href={`/api/v1/events/${id}/billing-detail`} target="_blank" rel="noopener noreferrer" className={buttonClasses("ghost", "sm")}>
                  <FileDown className="size-4" aria-hidden /> Detalle para facturar
                </a>
              ) : null}
            </div>
          </div>
          <Account
            title={client.client_name}
            subtitle={
              client.sale_net !== null ? `Venta aprobada ${formatMoney(client.sale_net)} + IVA` : "Sin presupuesto aprobado"
            }
            payments={client.payments}
            eventId={id}
            direction="IN"
            supplierId={null}
            editable={data.can_collect}
          />
        </section>
      ) : null}

      <section className="flex flex-col gap-3">
        <h2 className="font-semibold">Pagos a proveedores</h2>
        {data.suppliers.length === 0 ? (
          <p className="text-sm text-ink-muted">Todavía no hay proveedores: aparecen al aprobar el presupuesto.</p>
        ) : null}
        {data.suppliers.map((s) => (
          <Account
            key={s.supplier_id ?? "otros"}
            title={s.supplier_name}
            subtitle={[
              s.budgeted_cost !== null ? `Presupuestado ${formatMoney(s.budgeted_cost)}` : null,
              `Pagado ${formatMoney(s.paid)}`,
              s.pending !== "0.00" ? `Falta ${formatMoney(s.pending)}` : null,
            ]
              .filter(Boolean)
              .join(" · ")}
            payments={s.payments}
            eventId={id}
            direction="OUT"
            supplierId={s.supplier_id}
            editable={data.can_pay}
          />
        ))}
        {data.can_pay && !data.suppliers.some((s) => s.supplier_id === null) ? (
          <Account title="Otros pagos" subtitle="Sin proveedor del presupuesto" payments={[]} eventId={id} direction="OUT" supplierId={null} editable />
        ) : null}
      </section>
    </div>
  );
}
