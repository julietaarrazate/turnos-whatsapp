"use client";

import { useQuery } from "@tanstack/react-query";
import { ChevronLeft, ChevronRight } from "lucide-react";
import Link from "next/link";
import { useState } from "react";

import { Button } from "@/components/ui/button";
import { Notice } from "@/components/ui/notice";
import { PageHeader } from "@/components/ui/page-header";
import { api, errorMessage, unwrap } from "@/lib/api/client";
import { cn } from "@/lib/cn";
import { formatDay, todayInArgentina } from "@/lib/format/date";

import { clashes, type Entry, entriesByDay, monthGrid, shiftMonth } from "./calendar-days";

const KIND: Record<Entry["kind"], { label: string; chip: string; dot: string }> = {
  setup: { label: "Armado", chip: "bg-warning/15 text-ink", dot: "bg-warning" },
  event: { label: "Evento", chip: "bg-brand text-white", dot: "bg-brand" },
  teardown: { label: "Desarme", chip: "bg-subtle text-ink-muted", dot: "bg-ink-muted" },
  task: { label: "Tarea", chip: "border border-line text-ink", dot: "bg-accent" },
  piece: { label: "Pieza", chip: "border border-dashed border-line text-ink", dot: "bg-success" },
};
const WEEKDAYS = ["Lun", "Mar", "Mié", "Jue", "Vie", "Sáb", "Dom"];
const VISIBLE_PER_DAY = 3;

function monthTitle(month: string): string {
  const [y, m] = month.split("-").map(Number);
  const name = new Intl.DateTimeFormat("es-AR", { month: "long", timeZone: "UTC" }).format(new Date(Date.UTC(y, m - 1, 1)));
  return `${name.charAt(0).toUpperCase()}${name.slice(1)} ${y}`;
}

export function CalendarView() {
  const today = todayInArgentina();
  const [month, setMonth] = useState(today.slice(0, 7));
  const [selected, setSelected] = useState<string>(today);
  const days = monthGrid(month);
  const calendar = useQuery({
    queryKey: ["calendar", month],
    queryFn: async () =>
      unwrap(await api.GET("/api/v1/calendar", { params: { query: { start: days[0], end: days[days.length - 1] } } })),
  });
  const byDay = calendar.data ? entriesByDay(calendar.data, days) : new Map<string, Entry[]>();
  const clash = clashes(byDay);
  const selectedEntries = byDay.get(selected) ?? [];

  function go(delta: number) {
    const next = shiftMonth(month, delta);
    setMonth(next);
    setSelected(`${next}-01`);
  }

  return (
    <>
      <PageHeader
        title="Calendario"
        description="Armados, eventos, desarmes y lo que vence cada día."
        actions={
          <div className="flex items-center gap-1">
            <Button variant="ghost" size="sm" aria-label="Mes anterior" onClick={() => go(-1)}>
              <ChevronLeft className="size-4" aria-hidden />
            </Button>
            <Button
              variant="secondary"
              size="sm"
              onClick={() => {
                setMonth(today.slice(0, 7));
                setSelected(today);
              }}
            >
              Hoy
            </Button>
            <Button variant="ghost" size="sm" aria-label="Mes siguiente" onClick={() => go(1)}>
              <ChevronRight className="size-4" aria-hidden />
            </Button>
          </div>
        }
      />
      <h2 className="mb-2 text-lg font-semibold">{monthTitle(month)}</h2>
      <ul className="mb-3 flex flex-wrap gap-x-4 gap-y-1 text-xs text-ink-muted" aria-label="Referencias">
        {Object.values(KIND).map((k) => (
          <li key={k.label} className="flex items-center gap-1.5">
            <span className={cn("size-2.5 rounded-full", k.dot)} aria-hidden />
            {k.label}
          </li>
        ))}
        <li className="flex items-center gap-1.5">
          <span className="size-2.5 rounded-full ring-2 ring-danger" aria-hidden />
          Eventos que se pisan
        </li>
      </ul>
      {calendar.isError ? <Notice tone="error">{errorMessage(calendar.error)}</Notice> : null}

      <div className="grid grid-cols-7 overflow-hidden rounded-xl border border-line bg-surface text-sm" role="grid" aria-label={monthTitle(month)}>
        {WEEKDAYS.map((d) => (
          <div key={d} role="columnheader" className="border-b border-line px-1 py-1.5 text-center text-xs font-semibold text-ink-muted">
            {d}
          </div>
        ))}
        {days.map((day) => {
          const entries = byDay.get(day) ?? [];
          const outside = !day.startsWith(month);
          return (
            <button
              key={day}
              type="button"
              role="gridcell"
              aria-selected={selected === day}
              aria-label={`${formatDay(day)}${entries.length ? `, ${entries.length} cosas` : ""}`}
              onClick={() => setSelected(day)}
              className={cn(
                "flex min-h-16 flex-col items-stretch gap-0.5 border-b border-l border-line p-1 text-left first-of-type:border-l-0 sm:min-h-24 [&:nth-child(7n+1)]:border-l-0",
                outside && "bg-subtle/50 text-ink-muted",
                selected === day && "ring-2 ring-accent ring-inset",
              )}
            >
              <span
                className={cn(
                  "flex size-6 items-center justify-center rounded-full text-xs",
                  day === today && "bg-fill font-bold text-white",
                  clash.has(day) && "ring-2 ring-danger",
                )}
              >
                {Number(day.slice(8))}
              </span>
              {/* En el celular, puntitos; en la compu, el texto. */}
              <span className="flex flex-wrap gap-0.5 sm:hidden">
                {entries.slice(0, 6).map((e) => (
                  <span key={e.key} className={cn("size-1.5 rounded-full", KIND[e.kind].dot)} aria-hidden />
                ))}
              </span>
              <span className="hidden flex-col gap-0.5 sm:flex">
                {entries.slice(0, VISIBLE_PER_DAY).map((e) => (
                  <span key={e.key} className={cn("truncate rounded px-1 text-[11px] leading-4", KIND[e.kind].chip)}>
                    {e.title}
                  </span>
                ))}
                {entries.length > VISIBLE_PER_DAY ? (
                  <span className="text-[11px] text-ink-muted">+{entries.length - VISIBLE_PER_DAY} más</span>
                ) : null}
              </span>
            </button>
          );
        })}
      </div>

      <section className="mt-4" aria-live="polite">
        <h2 className="mb-2 font-semibold">
          {formatDay(selected)}
          {clash.has(selected) ? <span className="ml-2 text-sm font-normal text-danger">Hay eventos que se pisan</span> : null}
        </h2>
        {selectedEntries.length === 0 ? (
          <p className="text-sm text-ink-muted">Nada para este día.</p>
        ) : (
          <ul className="flex flex-col gap-2">
            {selectedEntries.map((e) => (
              <li key={e.key}>
                <Link
                  href={`/events/${e.eventId}${e.kind === "piece" ? "/pieces" : e.kind === "task" ? "/production" : ""}`}
                  className="flex items-start gap-3 rounded-xl border border-line bg-surface p-3 hover:bg-subtle"
                >
                  <span className={cn("mt-0.5 shrink-0 rounded px-1.5 text-xs font-semibold", KIND[e.kind].chip)}>{KIND[e.kind].label}</span>
                  <span className="min-w-0">
                    <span className="block truncate font-medium">{e.title}</span>
                    <span className="block truncate text-sm text-ink-muted">
                      {e.kind === "task" || e.kind === "piece" ? [e.event, e.who].filter(Boolean).join(" · ") : e.client}
                    </span>
                  </span>
                </Link>
              </li>
            ))}
          </ul>
        )}
      </section>
    </>
  );
}
