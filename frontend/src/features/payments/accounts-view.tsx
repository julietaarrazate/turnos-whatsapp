"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useState } from "react";

import { Notice } from "@/components/ui/notice";
import { PageHeader } from "@/components/ui/page-header";
import { useSession } from "@/features/auth/session";
import { api, errorMessage, unwrap } from "@/lib/api/client";
import type { Payment } from "@/lib/api/types";
import { cn } from "@/lib/cn";
import { formatMoney } from "@/lib/format/number";

import { kindLabel, paymentState } from "./labels";

type Direction = Payment["direction"];

/** Cuentas: lo que falta pagar a proveedores y cobrar a clientes, en todos los eventos. */
export function AccountsView() {
  const { can } = useSession();
  const seeCosts = can("cost.view");
  const seeSales = can("margin.view");
  const [direction, setDirection] = useState<Direction>(seeCosts ? "OUT" : "IN");
  const due = useQuery({
    queryKey: ["payments", "due", direction],
    queryFn: async () => unwrap(await api.GET("/api/v1/payments/due", { params: { query: { direction } } })),
    enabled: direction === "OUT" ? seeCosts : seeSales,
  });

  if (!seeCosts) return <Notice>No tenés acceso a las cuentas de la productora.</Notice>;

  const tabs: { value: Direction; label: string }[] = [
    { value: "OUT", label: "A pagar" },
    ...(seeSales ? [{ value: "IN" as const, label: "A cobrar" }] : []),
  ];

  return (
    <>
      <PageHeader title="Cuentas" description="Lo que falta pagar y cobrar en todos los eventos, por vencimiento." />
      <div role="tablist" className="mb-4 flex w-max gap-1 rounded-xl bg-subtle p-1">
        {tabs.map((t) => (
          <button
            key={t.value}
            type="button"
            role="tab"
            aria-selected={direction === t.value}
            onClick={() => setDirection(t.value)}
            className={cn(
              "min-h-10 rounded-lg px-4 text-sm",
              direction === t.value ? "bg-surface font-semibold shadow-sm" : "text-ink-muted hover:text-ink",
            )}
          >
            {t.label}
          </button>
        ))}
      </div>
      {due.isError ? <Notice tone="error">{errorMessage(due.error)}</Notice> : null}
      {due.data ? (
        <>
          <div className="mb-4 grid grid-cols-2 gap-3 sm:max-w-md">
            <div className="rounded-xl border border-line bg-surface p-3">
              <p className="text-xs text-ink-muted">{direction === "IN" ? "Falta cobrar" : "Falta pagar"}</p>
              <p className="text-lg font-semibold tabular-nums">{formatMoney(due.data.total)}</p>
            </div>
            <div className="rounded-xl border border-line bg-surface p-3">
              <p className="text-xs text-ink-muted">Vencido</p>
              <p className={cn("text-lg font-semibold tabular-nums", due.data.overdue_total !== "0.00" && "text-danger")}>
                {formatMoney(due.data.overdue_total)}
              </p>
            </div>
          </div>
          {due.data.items.length === 0 ? (
            <p className="text-sm text-ink-muted">{direction === "IN" ? "No hay cobros pendientes." : "No hay pagos pendientes."}</p>
          ) : (
            <ul className="flex flex-col gap-2">
              {due.data.items.map((p) => {
                const state = paymentState(p);
                return (
                  <li key={p.id}>
                    <Link
                      href={`/events/${p.event_id}/payments`}
                      className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-line bg-surface p-3 hover:bg-subtle"
                    >
                      <span className="min-w-0">
                        <span className="block font-medium">
                          {p.counterparty} · {kindLabel(p)}
                        </span>
                        <span className="block truncate text-sm text-ink-muted">
                          #{p.event_number} {p.event_name}
                        </span>
                      </span>
                      <span className="text-right">
                        <span className="block font-semibold tabular-nums">{formatMoney(p.amount, p.currency)}</span>
                        <span className={cn("block text-sm", state.tone === "late" ? "font-semibold text-danger" : "text-ink-muted")}>
                          {state.text}
                        </span>
                      </span>
                    </Link>
                  </li>
                );
              })}
            </ul>
          )}
        </>
      ) : null}
    </>
  );
}
