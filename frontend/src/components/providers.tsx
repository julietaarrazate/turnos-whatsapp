"use client";

import { QueryClient, QueryClientProvider, onlineManager } from "@tanstack/react-query";
import { useEffect, useState } from "react";

import { ThemeSync } from "@/features/theme/theme";
import { ApiError } from "@/lib/api/client";
import { persistOn, restore } from "@/lib/offline/persist";

export function Providers({ children }: { children: React.ReactNode }) {
  const [client] = useState(
    () =>
      new QueryClient({
        defaultOptions: {
          queries: {
            // Los errores 4xx no se reintentan: no van a cambiar solos.
            retry: (count, error) =>
              !(error instanceof ApiError && error.status < 500) && count < 2,
            refetchOnWindowFocus: false,
          },
        },
      }),
  );
  // Lo último que se vio queda en el celu (sin plata) para abrir la app sin señal.
  useEffect(() => {
    // React Query arranca suponiendo que hay señal: si se abre sin conexión, que lo sepa ya.
    onlineManager.setOnline(navigator.onLine);
    let stop = () => {};
    void restore(client).finally(() => {
      stop = persistOn(client);
    });
    return () => stop();
  }, [client]);
  return (
    <QueryClientProvider client={client}>
      <ThemeSync />
      {children}
    </QueryClientProvider>
  );
}
