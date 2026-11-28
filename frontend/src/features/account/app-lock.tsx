"use client";

import { Delete } from "lucide-react";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";

import { HandieMark } from "@/components/brand/handie-logo";
import { useSession } from "@/features/auth/session";
import { api, errorMessage, unwrap } from "@/lib/api/client";
import { cn } from "@/lib/cn";

import { lastActive, markActive, rememberLocked, shouldLock, wasLocked } from "./lock";

const DIGITS = ["1", "2", "3", "4", "5", "6", "7", "8", "9"] as const;

function LockScreen({ onUnlock }: { onUnlock: () => void }) {
  const { me, logout } = useSession();
  const router = useRouter();
  const [pin, setPin] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function check(value: string) {
    setBusy(true);
    setError(null);
    try {
      const result = unwrap(await api.POST("/api/v1/auth/pin/check", { body: { pin: value } }));
      if (result.ok) return onUnlock();
      if (result.attempts_left === 0) {
        // 5 intentos mal: el servidor ya cerró la sesión.
        router.replace("/login");
        return;
      }
      setError(`PIN incorrecto. ${result.attempts_left === 1 ? "Te queda 1 intento" : `Te quedan ${result.attempts_left} intentos`}.`);
      setPin("");
    } catch (err) {
      setError(errorMessage(err));
      setPin("");
    } finally {
      setBusy(false);
    }
  }

  function press(key: string) {
    if (busy) return;
    if (key === "del") return setPin((p) => p.slice(0, -1));
    if (!key || pin.length >= 4) return;
    const next = pin + key;
    setPin(next);
    if (next.length === 4) void check(next);
  }

  const first = me.user.name.trim().split(" ")[0];
  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label="Handie está bloqueada"
      className="fixed inset-0 z-50 flex flex-col items-center overflow-y-auto bg-bar px-6 pt-[calc(env(safe-area-inset-top)+3rem)] pb-[calc(env(safe-area-inset-bottom)+1.5rem)] text-white"
      onKeyDown={(e) => {
        if (/^\d$/.test(e.key)) press(e.key);
        if (e.key === "Backspace") press("del");
      }}
      tabIndex={-1}
    >
      {/* Un brillo suave de la marca detrás del logo. */}
      <div aria-hidden className="pointer-events-none absolute inset-x-0 top-0 h-80 bg-[radial-gradient(ellipse_at_top,rgba(194,51,142,0.35),transparent_70%)]" />
      <div className="relative flex w-full max-w-xs flex-1 flex-col items-center">
        <div className="flex size-20 items-center justify-center rounded-3xl bg-white shadow-lg shadow-black/20">
          <HandieMark className="size-14" />
        </div>
        <p className="mt-5 text-2xl font-bold tracking-tight">Hola, {first}</p>
        <p className="mt-1 text-sm text-white/70">Ingresá tu PIN para seguir</p>

        <div aria-label={`${pin.length} de 4 números`} className="mt-7 flex gap-5" role="status">
          {[0, 1, 2, 3].map((i) => (
            <span
              key={i}
              className={cn(
                "size-3.5 rounded-full border-2 border-white/80 transition-transform",
                i < pin.length && "scale-110 border-white bg-white",
              )}
            />
          ))}
        </div>
        <p aria-live="assertive" className="mt-3 min-h-5 text-center text-sm font-semibold text-[#ffb3d9]">
          {error}
        </p>

        <div className="mt-4 grid w-full grid-cols-3 gap-x-6 gap-y-4">
          {DIGITS.map((key) => (
            <button
              key={key}
              type="button"
              aria-label={key}
              disabled={busy}
              onClick={() => press(key)}
              className="mx-auto flex size-16 items-center justify-center rounded-full bg-white/10 text-2xl font-medium active:bg-white/25"
            >
              {key}
            </button>
          ))}
          {/* Última fila como el teclado del teléfono: *, 0 debajo del 8 y borrar. */}
          <span aria-hidden className="mx-auto flex size-16 items-center justify-center text-3xl font-medium text-white/60">
            *
          </span>
          <button
            type="button"
            aria-label="0"
            disabled={busy}
            onClick={() => press("0")}
            className="mx-auto flex size-16 items-center justify-center rounded-full bg-white/10 text-2xl font-medium active:bg-white/25"
          >
            0
          </button>
          <button
            type="button"
            aria-label="Borrar"
            disabled={busy}
            onClick={() => press("del")}
            className="mx-auto flex size-16 items-center justify-center rounded-full text-white/80 active:bg-white/15"
          >
            <Delete className="size-6" aria-hidden />
          </button>
        </div>

        <div className="mt-auto flex flex-col items-center gap-3 pt-8">
          <button type="button" onClick={() => void logout()} className="text-sm text-white/70 underline-offset-4 hover:underline">
            Salir y entrar con otra cuenta
          </button>
        </div>
      </div>
    </div>
  );
}

/** Tapa la app cuando se minimiza más de 1 minuto o queda quieta 5: la sesión sigue abierta. */
export function AppLock() {
  const { me } = useSession();
  const enabled = me.pin_enabled ?? false;
  const [locked, setLocked] = useState(false);
  const hiddenSince = useRef<number | null>(null);

  const lock = useCallback(() => {
    rememberLocked(true);
    setLocked(true);
  }, []);

  useEffect(() => {
    if (!enabled) {
      rememberLocked(false);
      return;
    }
    // Al abrir la app: bloqueada si quedó bloqueada o si pasó mucho desde la última vez.
    if (wasLocked() || shouldLock({ now: Date.now(), last: lastActive(), hiddenSince: null })) queueMicrotask(lock);
    else markActive();

    let lastMark = 0;
    const active = () => {
      const now = Date.now();
      if (now - lastMark > 5_000) {
        lastMark = now;
        markActive(now);
      }
    };
    const visibility = () => {
      if (document.visibilityState === "hidden") {
        hiddenSince.current = Date.now();
        return;
      }
      if (shouldLock({ now: Date.now(), last: lastActive(), hiddenSince: hiddenSince.current })) lock();
      hiddenSince.current = null;
    };
    const idle = window.setInterval(() => {
      if (document.visibilityState === "visible" && shouldLock({ now: Date.now(), last: lastActive(), hiddenSince: null })) lock();
    }, 15_000);
    const events = ["pointerdown", "keydown", "scroll", "touchstart"] as const;
    events.forEach((name) => window.addEventListener(name, active, { passive: true }));
    document.addEventListener("visibilitychange", visibility);
    return () => {
      window.clearInterval(idle);
      events.forEach((name) => window.removeEventListener(name, active));
      document.removeEventListener("visibilitychange", visibility);
    };
  }, [enabled, lock]);

  if (!enabled || !locked) return null;
  return (
    <LockScreen
      onUnlock={() => {
        markActive();
        rememberLocked(false);
        setLocked(false);
      }}
    />
  );
}
