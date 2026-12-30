"use client";

import { useQuery } from "@tanstack/react-query";
import { ChevronRight } from "lucide-react";
import Link from "next/link";
import { useState } from "react";

import { Notice } from "@/components/ui/notice";
import { EventStatusBadge } from "@/features/events/status";
import { api, errorMessage, unwrap } from "@/lib/api/client";
import type { Schemas } from "@/lib/api/types";
import { cn } from "@/lib/cn";
import { formatDay } from "@/lib/format/date";
import { formatMoney, formatPercentCompact } from "@/lib/format/number";

type Dashboard = Schemas["DashboardOut"];

export const dashboardQuery = (month: string) => ({
  queryKey: ["dashboard", month],
  queryFn: async () => unwrap(await api.GET("/api/v1/dashboard", { params: { query: { month } } })),
});

export function thisMonth(): string {
  return new Intl.DateTimeFormat("en-CA", { year: "numeric", month: "2-digit", timeZone: "America/Argentina/Buenos_Aires" })
    .format(new Date())
    .slice(0, 7);
}

function Kpi({ label, value, detail }: { label: string; value: string; detail?: string }) {
  return (
    <div className="min-w-0 rounded-2xl bg-surface p-4">
      <p className="text-xs text-ink-muted">{label}</p>
      <p className="mt-1 truncate text-xl font-bold tracking-tight tabular-nums sm:text-2xl">{value}</p>
      {detail ? <p className="mt-0.5 text-xs text-ink-muted">{detail}</p> : null}
    </div>
  );
}

function plural(count: number, one: string, many: string): string {
  return `${count} ${count === 1 ? one : many}`;
}

type Pending = Dashboard["todo"]["operations"][number];

/** Lo operativo, por evento: lleva a la pestaña Producción, donde se resuelve (y está el WhatsApp). */
function pendingText(p: Pending): string {
  const event = `#${p.event_number} ${p.event_name}`;
  switch (p.kind) {
    case "TASKS_OVERDUE":
      return `${plural(p.count, "tarea atrasada", "tareas atrasadas")} · ${event}`;
    case "TASKS_TODAY":
      return `${plural(p.count, "tarea", "tareas")} para hoy · ${event}`;
    case "TO_CONFIRM":
      return `${plural(p.count, "proveedor sin confirmar", "proveedores sin confirmar")} · ${event}${p.date ? ` (${formatDay(p.date)})` : ""}`;
    case "TO_PAY":
      return `${plural(p.count, "factura por pagar", "facturas por pagar")} · ${event}`;
  }
}

export interface SystemAlert {
  count: number;
  text: string;
  href: string;
  urgent?: boolean;
}

/** Lo que detecta el sistema (Inicio y Pendientes): se va solo cuando se resuelve. */
export function systemAlerts(data: Dashboard["todo"]): SystemAlert[] {
  return [
    // `?? []`: si el servidor todavía no se actualizó (deploy a destiempo), la sección no aparece.
    ...(data.operations ?? []).map((p) => ({
      count: p.count,
      text: pendingText(p),
      href: `/events/${p.event_id}/production`,
      urgent: p.kind === "TASKS_OVERDUE",
    })),
    { count: data.no_response, text: `${plural(data.no_response, "propuesta", "propuestas")} sin respuesta hace +${data.follow_up_days} días`, href: "/budgets" },
    { count: data.viewed_no_answer, text: `${plural(data.viewed_no_answer, "propuesta vista", "propuestas vistas")} y no respondida${data.viewed_no_answer === 1 ? "" : "s"}`, href: "/budgets" },
    { count: data.expiring, text: `${plural(data.expiring, "propuesta vence", "propuestas vencen")} en menos de 48 h`, href: "/budgets" },
    { count: data.stale_costs, text: `${plural(data.stale_costs, "costo desactualizado", "costos desactualizados")} en presupuestos abiertos`, href: "/budgets" },
  ].filter((item) => item.count > 0);
}

function Todo({ data }: { data: Dashboard["todo"] }) {
  const items = systemAlerts(data);
  return (
    <section aria-label="Para hacer hoy" className="flex flex-col gap-3">
      <h2 className="text-lg font-semibold tracking-tight">Para hacer hoy</h2>
      {items.length ? (
        <ul className="divide-y divide-line overflow-hidden rounded-2xl bg-surface">
          {items.map((item) => (
            <li key={item.text}>
              <Link href={item.href} className="flex min-h-12 items-center gap-3 px-4 py-3 text-sm hover:bg-subtle">
                <span className={`size-2 shrink-0 rounded-full ${item.urgent ? "bg-danger-fill" : "bg-warning"}`} aria-hidden />
                <span className="min-w-0 flex-1">{item.text}</span>
                <ChevronRight className="size-4 text-ink-muted" aria-hidden />
              </Link>
            </li>
          ))}
        </ul>
      ) : (
        <p className="rounded-2xl bg-surface px-4 py-3 text-sm text-ink-muted">Nada pendiente para hoy.</p>
      )}
    </section>
  );
}

function Upcoming({ events }: { events: Dashboard["upcoming"] }) {
  return (
    <section aria-label="Próximos eventos" className="flex flex-col gap-3">
      <div className="flex items-baseline justify-between">
        <h2 className="text-lg font-semibold tracking-tight">Próximos eventos</h2>
        <Link href="/events" className="text-sm font-medium text-ink-muted hover:text-ink">
          Ver eventos
        </Link>
      </div>
      {events.length ? (
        <ul className="divide-y divide-line overflow-hidden rounded-2xl bg-surface">
          {events.map((event) => (
            <li key={event.id}>
              <Link href={`/events/${event.id}`} className="flex flex-wrap items-center gap-x-3 gap-y-1 px-4 py-3 text-sm hover:bg-subtle">
                <span className="w-20 shrink-0 text-ink-muted">{formatDay(event.start_date)}</span>
                <span className="min-w-0 flex-1 truncate">
                  <span className="font-medium">{event.client_name}</span> · {event.name}
                </span>
                <EventStatusBadge status={event.status} />
                {event.margin !== null ? <span className="tabular-nums text-ink-muted">margen {formatPercentCompact(event.margin)}</span> : null}
              </Link>
            </li>
          ))}
        </ul>
      ) : (
        <p className="rounded-2xl bg-surface px-4 py-3 text-sm text-ink-muted">No hay eventos aprobados con fecha próxima.</p>
      )}
    </section>
  );
}

type Active = Dashboard["active"][number];

function todayLabel(): string {
  const text = new Intl.DateTimeFormat("es-AR", {
    weekday: "long",
    day: "numeric",
    month: "long",
    timeZone: "America/Argentina/Buenos_Aires",
  }).format(new Date());
  return text.charAt(0).toUpperCase() + text.slice(1);
}

/** El pulso: saludo y los tres números que importan al abrir la app. */
function Pulse({ greeting, active }: { greeting: string; active: Active[] | undefined }) {
  const late = active?.reduce((sum, e) => sum + e.late, 0);
  const ready = active?.reduce((sum, e) => sum + e.pieces_ready, 0);
  const total = active?.reduce((sum, e) => sum + e.pieces_total, 0);
  return (
    <section aria-label="Pulso" className="flex flex-col gap-5">
      <div>
        <p className="text-sm text-ink-muted">{todayLabel()}</p>
        <h1 className="text-[1.75rem] leading-tight font-bold tracking-tight sm:text-4xl">{greeting}</h1>
      </div>
      <dl className="grid grid-cols-3 divide-x divide-line">
        <div className="pr-3">
          <dd className="text-3xl font-bold tracking-tight tabular-nums">{active ? active.length : "—"}</dd>
          <dt className="text-xs text-ink-muted">eventos activos</dt>
        </div>
        <div className="px-3">
          <dd className={cn("text-3xl font-bold tracking-tight tabular-nums", late ? "text-danger" : "")}>{late ?? "—"}</dd>
          <dt className={cn("text-xs", late ? "font-semibold text-danger" : "text-ink-muted")}>{late === 1 ? "atraso" : "atrasos"}</dt>
        </div>
        <div className="pl-3">
          <dd className="text-3xl font-bold tracking-tight tabular-nums">{total ? `${ready}/${total}` : "—"}</dd>
          <dt className="text-xs text-ink-muted">piezas listas</dt>
        </div>
      </dl>
    </section>
  );
}

function ActiveEvents({ events }: { events: Active[] }) {
  return (
    <section aria-label="Eventos activos" className="flex flex-col gap-3">
      <div className="flex items-baseline justify-between">
        <h2 className="text-lg font-semibold tracking-tight">Eventos activos</h2>
        <Link href="/events" className="text-sm font-medium text-ink-muted hover:text-ink">
          Ver todos
        </Link>
      </div>
      {events.length === 0 ? (
        <p className="rounded-2xl bg-surface px-4 py-3 text-sm text-ink-muted">
          No hay eventos aprobados ni en producción.
        </p>
      ) : (
        <ul className="stagger grid grid-cols-1 gap-2.5 lg:grid-cols-2">
          {events.map((event) => (
            <li key={event.id}>
              <Link
                href={`/events/${event.id}/pieces`}
                className="press flex flex-col gap-3 rounded-2xl bg-surface p-4 hover:bg-surface/70"
              >
                <div className="flex items-start justify-between gap-2">
                  <div className="min-w-0">
                    <p className="truncate text-[1.0625rem] font-semibold tracking-tight">{event.name}</p>
                    <p className="truncate text-sm text-ink-muted">{event.client_name}</p>
                  </div>
                  {event.late ? (
                    <span className="flex shrink-0 items-center gap-1.5 text-xs font-semibold text-danger">
                      <span className="size-1.5 rounded-full bg-danger" aria-hidden />
                      {plural(event.late, "atraso", "atrasos")}
                    </span>
                  ) : null}
                </div>
                <div className="h-1 overflow-hidden rounded-full bg-subtle">
                  <div className="h-1 rounded-full bg-fill transition-[width] duration-300" style={{ width: `${event.progress}%` }} />
                </div>
                <div className="flex justify-between gap-2 text-xs text-ink-muted">
                  <span>
                    {event.pieces_total ? (
                      <>
                        <strong className="text-ink">{event.progress}%</strong> · {event.pieces_ready} de {event.pieces_total} piezas
                      </>
                    ) : (
                      "Sin piezas cargadas"
                    )}
                  </span>
                  <span>{event.mount_date ? `Montaje ${formatDay(event.mount_date)}` : "Fecha a confirmar"}</span>
                </div>
              </Link>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

/** A-01: qué está pasando con el negocio, en 5 segundos (PRODUCT_SPEC §4.1). */
export function DashboardView({ greeting }: { greeting: string }) {
  const [month, setMonth] = useState(thisMonth);
  const query = useQuery({
    // El pulso se mueve con el taller: cada minuto mientras está a la vista, y al volver a la app.
    refetchInterval: 60_000,
    refetchOnWindowFocus: true,
    ...dashboardQuery(month),
  });
  return (
    <div className="flex flex-col gap-8">
      <Pulse greeting={greeting} active={query.data?.active} />
      {query.isError ? <Notice tone="error">{errorMessage(query.error)}</Notice> : null}
      {query.data ? (
        <>
          <ActiveEvents events={query.data.active ?? []} />
          <Todo data={query.data.todo} />
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="text-lg font-semibold tracking-tight">Comercial</h2>
            <label className="flex items-center gap-2 text-sm">
              <span className="text-ink-muted">Mes</span>
              <input
                type="month"
                aria-label="Mes del tablero"
                value={month}
                onChange={(e) => e.target.value && setMonth(e.target.value)}
                className="h-9 rounded-full bg-surface px-3"
              />
            </label>
            {query.data.own_only ? <span className="w-full text-xs text-ink-muted">Tus presupuestos</span> : null}
          </div>
          <section aria-label="Indicadores" className="grid grid-cols-2 gap-3 lg:grid-cols-4">
            <Kpi label="Enviado" value={formatMoney(query.data.sent.amount)} detail={plural(query.data.sent.count, "presupuesto", "presupuestos")} />
            <Kpi label="Aceptado" value={formatMoney(query.data.accepted.amount)} detail={plural(query.data.accepted.count, "presupuesto", "presupuestos")} />
            <Kpi label="En negociación" value={formatMoney(query.data.in_negotiation.amount)} detail="hoy" />
            <Kpi
              label="Margen prom. aceptado"
              value={query.data.avg_margin ? formatPercentCompact(query.data.avg_margin) : "—"}
              detail={
                query.data.conversion.by_count !== null ? `Conversión 90 días: ${formatPercentCompact(query.data.conversion.by_count)}` : "Sin decisiones en 90 días"
              }
            />
          </section>
          <Upcoming events={query.data.upcoming} />
        </>
      ) : query.isPending ? (
        <p className="text-sm text-ink-muted">Cargando…</p>
      ) : null}
    </div>
  );
}
