/**
 * Guardado chico en el dispositivo (IndexedDB): lo último que se vio y lo que se anotó sin
 * señal. Si el navegador no deja (modo privado), queda en memoria: la app anda igual.
 */
const DB = "handie-offline";
const STORE = "kv";

let opening: Promise<IDBDatabase | null> | null = null;
const memory = new Map<string, unknown>();

function open(): Promise<IDBDatabase | null> {
  if (typeof indexedDB === "undefined") return Promise.resolve(null);
  opening ??= new Promise((resolve) => {
    try {
      const request = indexedDB.open(DB, 1);
      request.onupgradeneeded = () => request.result.createObjectStore(STORE);
      request.onsuccess = () => resolve(request.result);
      request.onerror = () => resolve(null);
    } catch {
      resolve(null);
    }
  });
  return opening;
}

function run<T>(mode: IDBTransactionMode, action: (store: IDBObjectStore) => IDBRequest<T>): Promise<T | undefined> {
  return open().then(
    (db) =>
      new Promise((resolve) => {
        if (!db) return resolve(undefined);
        try {
          const request = action(db.transaction(STORE, mode).objectStore(STORE));
          request.onsuccess = () => resolve(request.result);
          request.onerror = () => resolve(undefined);
        } catch {
          resolve(undefined);
        }
      }),
  );
}

export async function getItem<T>(key: string): Promise<T | undefined> {
  const stored = await run<T>("readonly", (s) => s.get(key) as IDBRequest<T>);
  return stored ?? (memory.get(key) as T | undefined);
}

export async function setItem(key: string, value: unknown): Promise<void> {
  memory.set(key, value);
  await run("readwrite", (s) => s.put(value, key));
}

export async function removeItem(key: string): Promise<void> {
  memory.delete(key);
  await run("readwrite", (s) => s.delete(key));
}
