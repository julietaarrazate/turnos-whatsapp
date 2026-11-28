"use client";

import { useQueryClient } from "@tanstack/react-query";
import { CloudOff, RefreshCw, Trash2 } from "lucide-react";
import { useCallback, useEffect, useState } from "react";

import { Button } from "@/components/ui/button";
import { type OutboxItem, discard, flush, subscribe } from "@/lib/offline/outbox";

function useOnline(): boolean {
  const [online, setOnline] = useState(true);
  useEffect(() => {
    const update = () => setOnline(navigator.onLine);
    update();
    window.addEventListener("online", update);
    window.addEventListener("offline", update);
    return () => {
      window.removeEventListener("online", update);
      window.removeEventListener("offline", update);
    };
  }, []);
  return online;
}

/**
 * Aviso de "sin señal" y lo anotado que falta mandar. Lo pendiente se manda solo al volver la
 * conexión (y cada 30 segundos mientras quede algo), y después se refrescan los datos.
 */
export function OfflineBar() {
  const online = useOnline();
  const queryClient = useQueryClient();
  const [items, setItems] = useState<OutboxItem[]>([]);
  const [sending, setSending] = useState(false);
  useEffect(() => subscribe(setItems), []);

  const send = useCallback(async () => {
    setSending(true);
    try {
      if ((await flush()) > 0) await queryClient.invalidateQueries();
    } finally {
      setSending(false);
    }
  }, [queryClient]);

  const waiting = items.filter((i) => !i.error);
  const failed = items.filter((i) => i.error);
  useEffect(() => {
    if (!online || waiting.length === 0) return;
    queueMicrotask(() => void send());
    const timer = setInterval(() => void send(), 30_000);
    return () => clearInterval(timer);
  }, [online, waiting.length, send]);

  if (online && items.length === 0) return null;
  return (
    <div role="status" className="mb-4 flex flex-col gap-2 rounded-xl border border-warning/40 bg-warning/10 px-3 py-2 text-sm print:hidden">
      {!online ? (
        <p className="flex items-center gap-2 font-medium">
          <CloudOff className="size-4 shrink-0" aria-hidden />
          Sin señal: ves lo último que se cargó. Lo que anotes se manda solo cuando vuelva la conexión.
        </p>
      ) : null}
      {waiting.length ? (
        <div className="flex flex-wrap items-center gap-2">
          <span>
            {waiting.length === 1 ? "1 cosa anotada sin enviar" : `${waiting.length} cosas anotadas sin enviar`}:{" "}
            {waiting.map((i) => i.label).join(" · ")}
          </span>
          {online ? (
            <Button size="sm" variant="secondary" loading={sending} onClick={() => void send()}>
              <RefreshCw className="size-4" aria-hidden /> Enviar ahora
            </Button>
          ) : null}
        </div>
      ) : null}
      {failed.map((i) => (
        <div key={i.id} className="flex flex-wrap items-center gap-2 text-danger">
          <span>
            No se pudo mandar «{i.label}»: {i.error}
          </span>
          <Button size="sm" variant="ghost" onClick={() => void discard(i.id)} aria-label={`Descartar ${i.label}`}>
            <Trash2 className="size-4" aria-hidden /> Descartar
          </Button>
        </div>
      ))}
    </div>
  );
}
