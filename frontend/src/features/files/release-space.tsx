"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { HardDriveDownload } from "lucide-react";
import { useState } from "react";

import { Button } from "@/components/ui/button";
import { Notice } from "@/components/ui/notice";
import { EVENTS_KEY } from "@/features/budgets/keys";
import { api, errorMessage, unwrap } from "@/lib/api/client";

const storageKey = (eventId: string) => [...EVENTS_KEY, "storage", eventId] as const;

/** "1,5 MB", "820 KB". */
export function formatSize(bytes: number): string {
  if (bytes < 1024 * 1024) return `${Math.max(1, Math.round(bytes / 1024))} KB`;
  return `${(bytes / (1024 * 1024)).toLocaleString("es-AR", { maximumFractionDigits: 1 })} MB`;
}

/** Liberar espacio de un evento cerrado: primero se baja el .zip, después se borran los archivos. */
export function ReleaseSpace({ eventId }: { eventId: string }) {
  const queryClient = useQueryClient();
  const [confirmed, setConfirmed] = useState(false);
  const storage = useQuery({
    queryKey: storageKey(eventId),
    queryFn: async () => unwrap(await api.GET("/api/v1/events/{event_id}/storage", { params: { path: { event_id: eventId } } })),
  });
  const release = useMutation({
    mutationFn: async () =>
      unwrap(await api.POST("/api/v1/events/{event_id}/release-files", { params: { path: { event_id: eventId } } })),
    onSuccess: (data) => {
      queryClient.setQueryData(storageKey(eventId), data);
      void queryClient.invalidateQueries({ queryKey: ["documents", "storage"] });
    },
  });
  const data = storage.data;
  if (!data || (!data.closed && data.released_files === 0)) return null;

  return (
    <section aria-label="Espacio del evento" className="rounded-xl border border-line bg-surface p-4">
      <h2 className="flex items-center gap-2 font-semibold">
        <HardDriveDownload className="size-4" aria-hidden /> Espacio del evento
      </h2>
      {data.released_files > 0 ? (
        <p className="mt-1 text-sm text-ink-muted">
          Se liberaron {data.released_files} archivo(s) ({formatSize(data.released_bytes)}). Están en el .zip que se descargó antes.
        </p>
      ) : null}
      {data.files > 0 ? (
        <>
          <p className="mt-1 text-sm">
            Las fotos, notas de voz, planos y archivos subidos ocupan <strong>{formatSize(data.bytes)}</strong> ({data.files} archivo(s)).
            {data.closed ? " El evento está cerrado: si ya los guardaste, podés liberar el lugar." : null}
          </p>
          {data.closed && data.can_release ? (
            <div className="mt-3 flex flex-col gap-2">
              <p className="text-sm text-ink-muted">
                1. Tocá <strong>Descargar todo</strong> y guardá el .zip (en la compu o en Drive). 2. Liberá el espacio. Los comprobantes de gastos
                y las OC no se borran.
              </p>
              <label className="flex items-center gap-2 text-sm">
                <input type="checkbox" className="size-4" checked={confirmed} onChange={(e) => setConfirmed(e.target.checked)} />
                Ya descargué el .zip y lo guardé
              </label>
              <div>
                <Button
                  variant="danger"
                  disabled={!confirmed}
                  loading={release.isPending}
                  onClick={() => {
                    if (window.confirm(`¿Borrar ${data.files} archivo(s) de Handie? No se pueden recuperar desde la app.`)) release.mutate();
                  }}
                >
                  Liberar {formatSize(data.bytes)}
                </Button>
              </div>
            </div>
          ) : null}
        </>
      ) : null}
      {release.isError ? <Notice tone="error">{errorMessage(release.error)}</Notice> : null}
    </section>
  );
}
