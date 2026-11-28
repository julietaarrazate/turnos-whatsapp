"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ImagePlus, Trash2 } from "lucide-react";
import { useState } from "react";

import { HandieMark } from "@/components/brand/handie-logo";
import { Button } from "@/components/ui/button";
import { TextAreaField, TextField } from "@/components/ui/field";
import { Notice } from "@/components/ui/notice";
import { PageHeader } from "@/components/ui/page-header";
import { useSession } from "@/features/auth/session";
import { api, errorMessage, unwrap } from "@/lib/api/client";
import type { Schemas } from "@/lib/api/types";

import { logoDataUri } from "./branding-image";

type Branding = Schemas["Branding"];

export const BRANDING_KEY = ["organization", "branding"] as const;

export function useBranding() {
  return useQuery({
    queryKey: BRANDING_KEY,
    queryFn: async () => unwrap(await api.GET("/api/v1/organization/branding")),
    staleTime: 5 * 60_000,
  });
}

const PRESETS = [
  { value: "#2b2fa8", label: "Azul Handie" },
  { value: "#c2338e", label: "Magenta" },
  { value: "#1b1d2e", label: "Negro" },
  { value: "#0f766e", label: "Verde" },
  { value: "#c2410c", label: "Naranja" },
];

/** Cómo se ve el encabezado de los documentos, en chico y en vivo. */
function Preview({ brand, organization }: { brand: Branding; organization: string }) {
  const color = brand.color ?? "#2b2fa8";
  return (
    <div aria-label="Vista previa del documento" className="overflow-hidden rounded-xl border border-line bg-white p-5 text-[#1b1d2e] shadow-sm">
      <div className="mb-4 h-1.5 rounded" style={{ background: color }} />
      <div className="flex items-start justify-between gap-4">
        {brand.logo ? (
          // eslint-disable-next-line @next/next/no-img-element -- data URI local
          <img src={brand.logo} alt="Logo" className="max-h-12 max-w-40 object-contain" />
        ) : (
          <span className="text-lg font-bold" style={{ color }}>
            {organization}
          </span>
        )}
        <div className="text-right text-[11px] leading-snug text-[#5b5f76]">
          <p className="font-semibold text-[#1b1d2e]">{organization}</p>
          {brand.address ? <p>{brand.address}</p> : null}
          {[brand.phone, brand.email].filter(Boolean).length ? <p>{[brand.phone, brand.email].filter(Boolean).join(" · ")}</p> : null}
          {brand.website ? <p>{brand.website}</p> : null}
        </div>
      </div>
      <div className="mt-5 border-l-4 pl-3" style={{ borderColor: color }}>
        <p className="text-[10px] font-bold tracking-widest uppercase" style={{ color }}>
          Propuesta Nº 12
        </p>
        <p className="text-base font-bold">Lanzamiento de producto</p>
      </div>
      <div className="mt-5 flex items-center justify-between border-t border-[#eceef5] pt-2 text-[10px] text-[#8a8fa3]">
        <span className="truncate">{brand.footer || organization}</span>
        <span className="flex items-center gap-1">
          <HandieMark className="size-3.5" /> Hecho con Handie
        </span>
      </div>
    </div>
  );
}

function Form({ initial, organization, canEdit }: { initial: Branding; organization: string; canEdit: boolean }) {
  const queryClient = useQueryClient();
  const [brand, setBrand] = useState<Branding>(initial);
  const [logoError, setLogoError] = useState<string | null>(null);
  const [saved, setSaved] = useState(false);
  const save = useMutation({
    mutationFn: async (body: Branding) => unwrap(await api.PUT("/api/v1/organization/branding", { body })),
    onSuccess: (data) => {
      queryClient.setQueryData(BRANDING_KEY, data);
      setSaved(true);
    },
  });
  const set = (patch: Partial<Branding>) => {
    setSaved(false);
    setBrand((b) => ({ ...b, ...patch }));
  };
  const text = (key: keyof Branding) => ({
    value: (brand[key] as string | null | undefined) ?? "",
    onChange: (e: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement>) => set({ [key]: e.target.value } as Partial<Branding>),
    disabled: !canEdit,
  });

  return (
    <div className="grid gap-6 lg:grid-cols-[1fr_22rem]">
      <form
        className="flex flex-col gap-5"
        onSubmit={(e) => {
          e.preventDefault();
          save.mutate(brand);
        }}
      >
        <section className="flex flex-col gap-3 rounded-xl border border-line bg-surface p-4">
          <h2 className="font-semibold">Logo y color</h2>
          <div className="flex flex-wrap items-center gap-3">
            {canEdit ? (
              <label className="inline-flex h-10 cursor-pointer items-center gap-2 rounded-lg border border-line px-4 text-sm font-medium hover:bg-subtle">
                <ImagePlus className="size-4" aria-hidden /> {brand.logo ? "Cambiar logo" : "Subir logo"}
                <input
                  type="file"
                  accept="image/png,image/jpeg,image/webp"
                  className="sr-only"
                  aria-label="Logo de la productora"
                  onChange={async (e) => {
                    const file = e.currentTarget.files?.[0];
                    e.currentTarget.value = "";
                    if (!file) return;
                    setLogoError(null);
                    try {
                      set({ logo: await logoDataUri(file) });
                    } catch (err) {
                      setLogoError(err instanceof Error ? err.message : "No se pudo leer la imagen");
                    }
                  }}
                />
              </label>
            ) : null}
            {brand.logo && canEdit ? (
              <Button type="button" variant="ghost" size="sm" onClick={() => set({ logo: null })}>
                <Trash2 className="size-4" aria-hidden /> Quitar logo
              </Button>
            ) : null}
            <p className="text-xs text-ink-muted">PNG o JPG; mejor con fondo transparente. Se achica solo.</p>
          </div>
          {logoError ? <Notice tone="error">{logoError}</Notice> : null}
          <fieldset className="flex flex-wrap items-center gap-2" disabled={!canEdit}>
            <legend className="mb-1 text-sm text-ink-muted">Color principal</legend>
            {PRESETS.map((p) => (
              <button
                key={p.value}
                type="button"
                aria-label={p.label}
                aria-pressed={brand.color === p.value}
                onClick={() => set({ color: p.value })}
                className="size-9 rounded-full border-2 border-white shadow ring-offset-2 aria-pressed:ring-2 aria-pressed:ring-accent"
                style={{ background: p.value }}
              />
            ))}
            <label className="ml-1 flex items-center gap-2 text-sm text-ink-muted">
              Otro
              <input
                type="color"
                aria-label="Elegir otro color"
                value={brand.color ?? "#2b2fa8"}
                onChange={(e) => set({ color: e.target.value })}
                className="h-9 w-12 cursor-pointer rounded border border-line bg-surface"
              />
            </label>
          </fieldset>
        </section>

        <section className="grid gap-3 rounded-xl border border-line bg-surface p-4 sm:grid-cols-2">
          <h2 className="font-semibold sm:col-span-2">Datos de contacto</h2>
          <TextField label="Email" type="email" maxLength={200} {...text("email")} />
          <TextField label="Teléfono" maxLength={60} {...text("phone")} />
          <TextField label="Web o Instagram" maxLength={200} {...text("website")} />
          <TextField label="Dirección" maxLength={300} {...text("address")} />
          <p className="text-xs text-ink-muted sm:col-span-2">
            El nombre, la razón social y el CUIT salen de Configuración → Organización.
          </p>
        </section>

        <section className="flex flex-col gap-3 rounded-xl border border-line bg-surface p-4">
          <h2 className="font-semibold">Textos que se repiten</h2>
          <p className="text-sm text-ink-muted">Salen solos en cada propuesta; al mandarla los podés cambiar para esa vez.</p>
          <TextField
            label="Vigencia de las propuestas (días)"
            type="number"
            min={1}
            max={120}
            value={brand.valid_days ?? 7}
            onChange={(e) => set({ valid_days: Number(e.target.value) || 7 })}
            disabled={!canEdit}
          />
          <TextAreaField label="Forma de pago" rows={2} maxLength={2000} placeholder="Ej.: 50 % al confirmar, saldo 7 días antes" {...text("payment_terms")} />
          <TextAreaField label="Condiciones" rows={4} maxLength={5000} placeholder="Ej.: Precios en pesos, sujetos a disponibilidad…" {...text("terms")} />
          <TextField label="Pie de página" maxLength={300} placeholder="Ej.: Productora SA · Av. Corrientes 1234, CABA" {...text("footer")} />
        </section>

        {save.isError ? <Notice tone="error">{errorMessage(save.error)}</Notice> : null}
        {saved ? <Notice tone="success">Listo: los próximos documentos salen con esta plantilla.</Notice> : null}
        {canEdit ? (
          <div>
            <Button type="submit" loading={save.isPending}>
              Guardar plantilla
            </Button>
          </div>
        ) : (
          <Notice>Solo quien administra la productora puede cambiar la plantilla.</Notice>
        )}
      </form>
      <aside className="lg:sticky lg:top-6 lg:self-start">
        <p className="mb-2 text-sm font-medium text-ink-muted">Así se ven tus documentos</p>
        <Preview brand={brand} organization={organization} />
      </aside>
    </div>
  );
}

/** Configuración → Documentos: la plantilla de presupuestos, órdenes de compra y recibos. */
export function BrandingSettings() {
  const { me, can } = useSession();
  const branding = useBranding();
  const organization = me.memberships.find((m) => m.organization_id === me.active_organization_id)?.organization_name ?? "";
  return (
    <>
      <PageHeader title="Documentos" description="Logo, color, contacto y textos de tus presupuestos, órdenes de compra y recibos." />
      {branding.isError ? <Notice tone="error">{errorMessage(branding.error)}</Notice> : null}
      {branding.data ? <Form initial={branding.data} organization={organization} canEdit={can("org.settings.manage")} /> : null}
    </>
  );
}
