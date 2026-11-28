/**
 * Lo último que se vio, guardado en el celu para abrir la app sin señal: los datos del día
 * (eventos, piezas, tareas, proveedores con su teléfono, la ficha del lugar, el calendario).
 *
 * Seguridad: solo una lista de consultas sin plata, y además se borra cualquier campo de costos
 * o precios antes de guardar. Se borra todo al cerrar sesión y vence a los 7 días.
 */
import { type DehydratedState, type Query, type QueryClient, dehydrate, hydrate } from "@tanstack/react-query";

import { getItem, removeItem, setItem } from "./store";

const KEY = "query-cache";
export const MAX_AGE_MS = 7 * 24 * 60 * 60 * 1000;

/** Prefijos de las consultas que sirven sin señal (sin plata). */
const ALLOWED: readonly (readonly string[])[] = [
  ["auth", "me"],
  ["events", "detail"],
  ["events", "list"],
  ["events", "pieces"],
  ["events", "production"],
  ["venue-sheet"],
  ["my-work"],
  ["calendar"],
  ["catalog", "categories"], // para anotar un gasto sin señal
];

/** Campos con plata que nunca se guardan en el dispositivo. */
const MONEY = new Set(["budgeted_cost", "cost_total", "margin", "sale_net", "total", "amount", "amount_base", "profit"]);

export function persistable(queryKey: readonly unknown[]): boolean {
  return ALLOWED.some((prefix) => prefix.every((part, i) => queryKey[i] === part));
}

export function withoutMoney<T>(value: T): T {
  if (Array.isArray(value)) return value.map(withoutMoney) as T;
  if (value && typeof value === "object") {
    return Object.fromEntries(
      Object.entries(value as Record<string, unknown>).map(([k, v]) => [k, MONEY.has(k) ? null : withoutMoney(v)]),
    ) as T;
  }
  return value;
}

interface Saved {
  savedAt: number;
  state: DehydratedState;
}

export function snapshot(client: QueryClient): DehydratedState {
  const state = dehydrate(client, {
    shouldDehydrateQuery: (query: Query) => query.state.status === "success" && persistable(query.queryKey),
  });
  return { ...state, queries: state.queries.map((q) => ({ ...q, state: { ...q.state, data: withoutMoney(q.state.data) } })) };
}

export async function restore(client: QueryClient, now = Date.now()): Promise<void> {
  const saved = await getItem<Saved>(KEY);
  if (!saved) return;
  if (now - saved.savedAt > MAX_AGE_MS) {
    await removeItem(KEY);
    return;
  }
  hydrate(client, saved.state);
}

/** Guarda (con un respiro) cada vez que cambia algo de la lista. Devuelve cómo dejar de escuchar. */
export function persistOn(client: QueryClient, delayMs = 1500): () => void {
  let timer: ReturnType<typeof setTimeout> | null = null;
  const unsubscribe = client.getQueryCache().subscribe((event) => {
    if (event.type !== "updated" || !persistable(event.query.queryKey)) return;
    if (timer) clearTimeout(timer);
    timer = setTimeout(() => {
      void setItem(KEY, { savedAt: Date.now(), state: snapshot(client) } satisfies Saved);
    }, delayMs);
  });
  return () => {
    if (timer) clearTimeout(timer);
    unsubscribe();
  };
}

export async function forgetCache(): Promise<void> {
  await removeItem(KEY);
}
