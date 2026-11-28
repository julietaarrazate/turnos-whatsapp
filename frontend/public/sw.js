// Service worker: app instalable y que abre sin señal.
// - Código y estilos (/_next/static, nombres con huella: nunca cambian): del celu primero.
// - Pantallas: de la red primero; si no hay señal, la última versión guardada. Las pantallas con
//   un ID son la misma plantilla para todos (ver next.config): se guardan una sola vez.
// - Datos de la API: NUNCA acá. La app guarda aparte una lista corta sin plata (lib/offline).
const CACHE = "shell-v3";
const PAGES = "pages-v2";
const OFFLINE_URL = "/offline";
const KEEP = [CACHE, PAGES];

// Las pantallas que se arman en el momento (links públicos, invitaciones) no se guardan.
const ON_REQUEST = /^\/(p|a|invite|reset-password)\//;

/** La plantilla de cada pantalla con ID (igual que los rewrites de next.config). */
function templatePath(pathname) {
  const rules = [
    [/^\/events\/(?!_$)[^/]+\/pieces\/(?!_$)[^/]+$/, () => "/events/_/pieces/_"],
    [/^\/events\/(?!_$)[^/]+\/(budgets|expenses|files|pieces|payments|production|profitability|run-sheet)$/, (m) => `/events/_/${m[1]}`],
    [/^\/events\/(?!_$)[^/]+$/, () => "/events/_"],
    [/^\/budgets\/(?!_$|new$)[^/]+\/compare$/, () => "/budgets/_/compare"],
    [/^\/budgets\/(?!_$|new$)[^/]+$/, () => "/budgets/_"],
    [/^\/catalog\/(?!_$|new$|import$|bulk-increase$|packages$)[^/]+$/, () => "/catalog/_"],
    [/^\/clients\/(?!_$|new$)[^/]+$/, () => "/clients/_"],
    [/^\/suppliers\/(?!_$|new$)[^/]+$/, () => "/suppliers/_"],
  ];
  for (const [pattern, to] of rules) {
    const match = pathname.match(pattern);
    if (match) return to(match);
  }
  return pathname;
}

self.addEventListener("install", (event) => {
  event.waitUntil(caches.open(CACHE).then((cache) => cache.add(OFFLINE_URL)));
  self.skipWaiting();
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches
      .keys()
      .then((keys) => Promise.all(keys.filter((k) => !KEEP.includes(k)).map((k) => caches.delete(k))))
      .then(() => self.clients.claim()),
  );
});

async function page(request) {
  const url = new URL(request.url);
  const key = new URL(templatePath(url.pathname), url.origin).href;
  try {
    const response = await fetch(request);
    if (response.ok && !response.redirected && !ON_REQUEST.test(url.pathname)) {
      const copy = response.clone();
      caches.open(PAGES).then((cache) => cache.put(key, copy));
    }
    return response;
  } catch {
    const cached = (await caches.match(key, { cacheName: PAGES })) || (await caches.match(OFFLINE_URL));
    return cached || Response.error();
  }
}

/**
 * Lo que pide la app al pasar de una pantalla a otra sin recargar (cabecera RSC de Next): mismo
 * criterio que las pantallas, guardado por plantilla y por tipo (completo o adelanto).
 */
async function screenData(request) {
  const url = new URL(request.url);
  const prefetch = request.headers.get("Next-Router-Prefetch") ? "1" : "0";
  const key = new URL(`${templatePath(url.pathname)}?__rsc=${prefetch}`, url.origin).href;
  try {
    const response = await fetch(request);
    if (response.ok && !ON_REQUEST.test(url.pathname)) {
      const copy = response.clone();
      caches.open(PAGES).then((cache) => cache.put(key, copy));
    }
    return response;
  } catch {
    const cached =
      (await caches.match(key, { cacheName: PAGES })) ||
      (await caches.match(new URL(`${templatePath(url.pathname)}?__rsc=${prefetch === "1" ? "0" : "1"}`, url.origin).href, { cacheName: PAGES }));
    return cached || Response.error();
  }
}

async function asset(request) {
  const cached = await caches.match(request, { cacheName: CACHE });
  if (cached) return cached;
  const response = await fetch(request);
  if (response.ok) {
    const copy = response.clone();
    caches.open(CACHE).then((cache) => cache.put(request, copy));
  }
  return response;
}

self.addEventListener("fetch", (event) => {
  const { request } = event;
  if (request.method !== "GET") return;
  const url = new URL(request.url);
  if (url.origin !== self.location.origin || url.pathname.startsWith("/api/")) return;
  if (request.mode === "navigate") {
    event.respondWith(page(request));
  } else if (request.headers.get("RSC") === "1") {
    event.respondWith(screenData(request));
  } else if (url.pathname.startsWith("/_next/static/")) {
    event.respondWith(asset(request));
  }
});

// Avisos al teléfono (Web Push): el servidor manda título, texto y a dónde ir al tocarlo.
self.addEventListener("push", (event) => {
  let data = {};
  try {
    data = event.data ? event.data.json() : {};
  } catch {
    data = { body: event.data ? event.data.text() : "" };
  }
  event.waitUntil(
    self.registration.showNotification(data.title || "Handie", {
      body: data.body || "",
      icon: "/icons/icon-192.png",
      badge: "/icons/icon-192.png",
      data: { url: data.url || "/activity" },
    }),
  );
});

self.addEventListener("notificationclick", (event) => {
  event.notification.close();
  const url = new URL(event.notification.data?.url || "/activity", self.location.origin).href;
  event.waitUntil(
    self.clients.matchAll({ type: "window", includeUncontrolled: true }).then((windows) => {
      const open = windows.find((w) => w.url.startsWith(self.location.origin));
      if (open) {
        open.focus();
        return open.navigate(url);
      }
      return self.clients.openWindow(url);
    }),
  );
});
