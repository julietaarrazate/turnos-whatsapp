"use client";

import { useQuery } from "@tanstack/react-query";
import { Copy, FileDown, MapPin, MessageCircle, Phone } from "lucide-react";
import { useState } from "react";

import { Button, buttonClasses } from "@/components/ui/button";
import { Notice } from "@/components/ui/notice";
import { PIECE_STATUS } from "@/features/events/event-pieces";
import { HIRE, productionKey } from "@/features/events/event-production";
import { venueKey } from "@/features/venues/venue-sheet";
import { api, errorMessage, unwrap } from "@/lib/api/client";
import { formatDay } from "@/lib/format/date";
import { formatQuantity } from "@/lib/format/number";

import { useEvent } from "./event-detail";
import { piecesKey } from "./event-pieces";
import { activeSuppliers, formatRange, piecesToBring, runSheetDates, runSheetText } from "./run-sheet";
import { whatsappLink } from "./supplier-message";

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section className="break-inside-avoid rounded-xl border border-line bg-surface p-4 print:border-0 print:p-0">
      <h2 className="mb-2 text-sm font-semibold tracking-wide text-ink-muted uppercase">{title}</h2>
      {children}
    </section>
  );
}

function Row({ label, value }: { label: string; value: React.ReactNode }) {
  return (
    <div className="flex flex-col gap-0.5 sm:flex-row sm:gap-3">
      <dt className="shrink-0 text-sm text-ink-muted sm:w-36">{label}</dt>
      <dd className="text-sm whitespace-pre-line">{value}</dd>
    </div>
  );
}

/** Hoja de ruta: todo lo que el equipo necesita el día del armado, en una pantalla y sin plata. */
export function EventRunSheet({ id }: { id: string }) {
  const event = useEvent(id);
  const production = useQuery({
    queryKey: productionKey(id),
    queryFn: async () => unwrap(await api.GET("/api/v1/events/{event_id}/production", { params: { path: { event_id: id } } })),
  });
  const pieces = useQuery({
    queryKey: piecesKey(id),
    queryFn: async () => unwrap(await api.GET("/api/v1/events/{event_id}/pieces", { params: { path: { event_id: id } } })),
  });
  const venue = useQuery({
    queryKey: venueKey(id),
    queryFn: async () => unwrap(await api.GET("/api/v1/events/{event_id}/venue-sheet", { params: { path: { event_id: id } } })),
  });
  const [copied, setCopied] = useState(false);

  if (event.isError) return <Notice tone="error">{errorMessage(event.error)}</Notice>;
  if (!event.data) return <p className="text-sm text-ink-muted">Cargando…</p>;

  const data = event.data;
  const dates = runSheetDates(data);
  const sheet = venue.data?.sheet ?? null;
  const suppliers = activeSuppliers(production.data);
  const toBring = piecesToBring(pieces.data?.pieces ?? []);
  const tasks = (production.data?.tasks ?? []).filter((t) => t.status !== "DONE");
  const text = runSheetText({ event: data, production: production.data, pieces: pieces.data?.pieces, venue: venue.data });

  async function copy() {
    try {
      await navigator.clipboard.writeText(text);
      setCopied(true);
      setTimeout(() => setCopied(false), 2500);
    } catch {
      setCopied(false);
    }
  }

  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap gap-2 print:hidden">
        <a href={whatsappLink(text, null)} target="_blank" rel="noopener noreferrer" className={buttonClasses("primary")}>
          <MessageCircle className="size-4" aria-hidden /> Mandar por WhatsApp
        </a>
        <Button variant="secondary" onClick={() => void copy()}>
          <Copy className="size-4" aria-hidden /> {copied ? "Copiada" : "Copiar texto"}
        </Button>
        <a href={`/api/v1/events/${id}/run-sheet/pdf`} target="_blank" rel="noopener noreferrer" className={buttonClasses("secondary")}>
          <FileDown className="size-4" aria-hidden /> Descargar PDF
        </a>
      </div>
      <p className="text-sm text-ink-muted print:hidden">
        Se arma sola con lo cargado en el evento. No incluye costos ni precios: la podés mandar a todo el equipo.
      </p>

      <h1 className="hidden text-xl font-bold print:block">
        Hoja de ruta · #{data.number} {data.name}
      </h1>

      <Section title="Fechas">
        <dl className="flex flex-col gap-1.5">
          {!dates.event ? <Row label="Evento" value="Fecha a confirmar" /> : null}
          {dates.setup ? <Row label="Armado" value={formatRange(dates.setup)} /> : null}
          {dates.event ? <Row label="Evento" value={formatRange(dates.event)} /> : null}
          {dates.teardown ? <Row label="Desarme" value={formatRange(dates.teardown)} /> : null}
          <Row label="Cliente" value={data.client_name} />
          {data.responsible_name ? <Row label="Responsable" value={data.responsible_name} /> : null}
        </dl>
      </Section>

      <Section title="Lugar">
        {data.venue || data.city || sheet ? (
          <dl className="flex flex-col gap-1.5">
            <Row label="Lugar" value={[data.venue, data.city].filter(Boolean).join(", ") || "—"} />
            {sheet?.address ? <Row label="Dirección" value={sheet.address} /> : null}
            {sheet?.maps_url ? (
              <Row
                label="Mapa"
                value={
                  <a href={sheet.maps_url} target="_blank" rel="noopener noreferrer" className="inline-flex items-center gap-1 text-accent underline">
                    <MapPin className="size-4" aria-hidden /> Abrir en el mapa
                  </a>
                }
              />
            ) : null}
            {sheet?.load_in ? <Row label="Carga y accesos" value={sheet.load_in} /> : null}
            {sheet?.measures ? <Row label="Medidas" value={sheet.measures} /> : null}
            {sheet?.rules ? <Row label="Reglas del lugar" value={sheet.rules} /> : null}
            {sheet?.contacts ? <Row label="Contactos" value={sheet.contacts} /> : null}
          </dl>
        ) : (
          <p className="text-sm text-ink-muted">Sin lugar cargado. Se completa en el resumen del evento.</p>
        )}
      </Section>

      <Section title="Proveedores">
        {production.data && !production.data.started ? (
          <p className="text-sm text-ink-muted">La producción todavía no empezó: los proveedores aparecen al iniciarla.</p>
        ) : suppliers.length === 0 ? (
          <p className="text-sm text-ink-muted">Sin proveedores.</p>
        ) : (
          <ul className="flex flex-col divide-y divide-line">
            {suppliers.map((s) => (
              <li key={s.id} className="flex flex-col gap-1 py-2 first:pt-0 last:pb-0">
                <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
                  <span className="font-medium">{s.supplier_name ?? "Propio"}</span>
                  <span className="text-xs text-ink-muted">{HIRE[s.status].label}</span>
                  {s.contact_phone ? (
                    <span className="ml-auto flex gap-3 text-sm print:ml-0">
                      <a href={`tel:${s.contact_phone}`} className="inline-flex items-center gap-1 text-accent">
                        <Phone className="size-4" aria-hidden /> {s.contact_name ?? s.contact_phone}
                      </a>
                      <a
                        href={whatsappLink("Hola!", s.contact_phone)}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="inline-flex items-center gap-1 text-accent print:hidden"
                      >
                        <MessageCircle className="size-4" aria-hidden /> WhatsApp
                      </a>
                    </span>
                  ) : null}
                </div>
                <ul className="text-sm text-ink-muted">
                  {s.items.map((item) => (
                    <li key={item.line_key}>
                      {formatQuantity(item.quantity)} {item.unit_code} · {item.name}
                    </li>
                  ))}
                </ul>
              </li>
            ))}
          </ul>
        )}
      </Section>

      {toBring.length ? (
        <Section title="Piezas a llevar">
          <ul className="flex flex-col gap-1 text-sm">
            {toBring.map((p) => (
              <li key={p.id} className="flex flex-wrap gap-x-2">
                <span className="font-medium">{p.name}</span>
                <span className="text-ink-muted">· {PIECE_STATUS[p.status].label}</span>
                {p.assignee_name ? <span className="text-ink-muted">· {p.assignee_name}</span> : null}
                {p.late ? <span className="font-semibold text-danger">· Atrasada</span> : null}
              </li>
            ))}
          </ul>
        </Section>
      ) : null}

      {tasks.length ? (
        <Section title="Pendientes">
          <ul className="flex flex-col gap-1 text-sm">
            {tasks.map((t) => (
              <li key={t.id}>
                {t.title}
                <span className="text-ink-muted">
                  {t.assignee_name ? ` · ${t.assignee_name}` : ""}
                  {t.due_date ? ` · ${formatDay(t.due_date)}` : ""}
                </span>
              </li>
            ))}
          </ul>
        </Section>
      ) : null}

      {data.notes ? (
        <Section title="Notas">
          <p className="text-sm whitespace-pre-line">{data.notes}</p>
        </Section>
      ) : null}
    </div>
  );
}
