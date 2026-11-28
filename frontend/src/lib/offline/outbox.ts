/**
 * Lo que se anota sin señal (gastos, avances de piezas) queda en el celu y se manda solo cuando
 * vuelve la conexión. Cada envío lleva su Idempotency-Key: reenviar nunca duplica.
 */
import { getItem, setItem } from "./store";

export interface OutboxItem {
  id: string; // también es la Idempotency-Key
  path: string; // /api/v1/...
  body: unknown;
  label: string; // "Gasto: Flete · $ 15.000" para mostrar en la lista
  createdAt: number;
  error?: string; // el servidor lo rechazó (no se reintenta solo)
}

const KEY = "outbox";
type Listener = (items: OutboxItem[]) => void;
const listeners = new Set<Listener>();
let cache: OutboxItem[] | null = null;

async function load(): Promise<OutboxItem[]> {
  cache ??= (await getItem<OutboxItem[]>(KEY)) ?? [];
  return cache;
}

async function save(items: OutboxItem[]): Promise<void> {
  cache = items;
  await setItem(KEY, items);
  for (const listener of listeners) listener(items);
}

export async function pending(): Promise<OutboxItem[]> {
  return [...(await load())];
}

export function subscribe(listener: Listener): () => void {
  listeners.add(listener);
  void load().then(listener);
  return () => listeners.delete(listener);
}

export async function enqueue(item: Omit<OutboxItem, "createdAt">): Promise<void> {
  const items = await load();
  if (items.some((i) => i.id === item.id)) return;
  await save([...items, { ...item, createdAt: Date.now() }]);
}

export async function discard(id: string): Promise<void> {
  await save((await load()).filter((i) => i.id !== id));
}

export async function clearOutbox(): Promise<void> {
  await save([]);
}

/** Sin red: el fetch ni llegó al servidor (o el navegador ya sabe que no hay conexión). */
export function isNetworkError(error: unknown): boolean {
  if (typeof navigator !== "undefined" && navigator.onLine === false) return true;
  return error instanceof TypeError;
}

type Send = (item: OutboxItem) => Promise<Response>;

const defaultSend: Send = (item) =>
  fetch(item.path, {
    method: "POST",
    credentials: "same-origin",
    headers: { "Content-Type": "application/json", "X-Requested-With": "fetch", "Idempotency-Key": item.id },
    body: JSON.stringify(item.body),
  });

let flushing: Promise<number> | null = null;

/**
 * Manda lo pendiente, en orden. Corta al primer corte de red (se reintenta después). Un 401
 * (sesión vencida) también corta: lo pendiente se manda al volver a entrar. Otro rechazo del
 * servidor queda marcado con el error para que la persona decida. Devuelve cuántos se mandaron.
 */
export function flush(send: Send = defaultSend): Promise<number> {
  flushing ??= (async () => {
    let sent = 0;
    for (const item of await pending()) {
      if (item.error) continue;
      let response: Response;
      try {
        response = await send(item);
      } catch {
        break; // sin red
      }
      if (response.ok) {
        await discard(item.id);
        sent++;
      } else if (response.status === 401 || response.status >= 500) {
        break;
      } else {
        let detail = "El servidor no lo aceptó";
        try {
          detail = ((await response.json()) as { detail?: string }).detail ?? detail;
        } catch {
          // sin cuerpo legible
        }
        await save((await load()).map((i) => (i.id === item.id ? { ...i, error: detail } : i)));
      }
    }
    return sent;
  })().finally(() => {
    flushing = null;
  });
  return flushing;
}
