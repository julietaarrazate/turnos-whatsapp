"use client";

import {
  useInfiniteQuery,
  useMutation,
  useQuery,
  useQueryClient,
} from "@tanstack/react-query";
import {
  ArrowLeft,
  AtSign,
  Camera,
  ListTodo,
  MessagesSquare,
  Mic,
  Send,
  Trash2,
  X,
} from "lucide-react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useEffect, useMemo, useRef, useState } from "react";

import { Notice } from "@/components/ui/notice";
import { VoiceRecorder, voiceFilename } from "@/features/pieces/voice-recorder";
import { TODOS_KEY } from "@/features/todos/todos";
import { api, errorMessage, unwrap } from "@/lib/api/client";
import type { Schemas } from "@/lib/api/types";
import { cn } from "@/lib/cn";
import { shrinkImage, toBase64, uploadName } from "@/lib/files";
import { LIVE } from "@/lib/live";

type Message = Schemas["MessageOut"];
type Channel = Schemas["ChannelOut"];
type Person = Schemas["Person"];

export const CHAT_KEY = ["chat"] as const;
const channelsKey = [...CHAT_KEY, "channels"] as const;
const messagesKey = (eventId: string | null) =>
  [...CHAT_KEY, "messages", eventId ?? "general"] as const;

const TZ = "America/Argentina/Buenos_Aires";
const dayFmt = new Intl.DateTimeFormat("en-CA", { timeZone: TZ });
const timeFmt = new Intl.DateTimeFormat("es-AR", {
  timeZone: TZ,
  hour: "2-digit",
  minute: "2-digit",
});
const shortFmt = new Intl.DateTimeFormat("es-AR", {
  timeZone: TZ,
  day: "2-digit",
  month: "2-digit",
});

function when(iso: string): string {
  const d = new Date(iso);
  const time = timeFmt.format(d);
  return dayFmt.format(d) === dayFmt.format(new Date())
    ? time
    : `${shortFmt.format(d)} ${time}`;
}

export function useChannels() {
  return useQuery({
    ...LIVE,
    queryKey: channelsKey,
    queryFn: async () => unwrap(await api.GET("/api/v1/chat/channels")),
  });
}

export function chatLabel(count: number): string {
  return count ? `Chat: ${count > 98 ? "más de 99" : count} sin leer` : "Chat";
}

/** El botón del chat en el encabezado, con los mensajes sin leer. */
export function ChatButton({
  tone = "onBrand",
}: {
  tone?: "onBrand" | "onSurface";
}) {
  const count = useChannels().data?.unread ?? 0;
  return (
    <Link
      href="/chat"
      aria-label={chatLabel(count)}
      className={cn(
        "relative flex size-11 shrink-0 items-center justify-center rounded-full",
        tone === "onBrand"
          ? "press bg-ink/[0.06] text-ink hover:bg-ink/10"
          : "text-ink-muted hover:bg-subtle hover:text-ink",
      )}
    >
      <MessagesSquare className="size-5" aria-hidden />
      {count ? (
        <span className="absolute top-1 right-1 flex h-[18px] min-w-[18px] items-center justify-center rounded-full bg-magenta px-1 text-[11px] font-bold text-white">
          {count > 98 ? "99+" : count}
        </span>
      ) : null}
    </Link>
  );
}

/** Los sin leer, para el menú lateral. */
export function ChatCount() {
  const count = useChannels().data?.unread ?? 0;
  if (!count) return null;
  return (
    <span
      className="ml-auto rounded-full bg-magenta px-1.5 text-[11px] font-bold text-white"
      aria-label={chatLabel(count)}
    >
      {count > 98 ? "99+" : count}
    </span>
  );
}

/** El texto con las menciones resaltadas. */
function Body({ message }: { message: Message }) {
  if (message.body === null)
    return <span className="italic opacity-70">Mensaje borrado</span>;
  const names = message.mentions
    .map((p) => `@${p.name}`)
    .sort((a, b) => b.length - a.length);
  if (!names.length) return <>{message.body}</>;
  const escaped = names.map((n) => n.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"));
  const parts = message.body.split(new RegExp(`(${escaped.join("|")})`, "g"));
  return (
    <>
      {parts.map((part, i) =>
        names.includes(part) ? (
          <strong key={i} className="font-bold">
            {part}
          </strong>
        ) : (
          <span key={i}>{part}</span>
        ),
      )}
    </>
  );
}

function Bubble({
  message,
  eventId,
}: {
  message: Message;
  eventId: string | null;
}) {
  const queryClient = useQueryClient();
  const [open, setOpen] = useState(false);
  const [saved, setSaved] = useState(false);
  const remove = useMutation({
    mutationFn: async () =>
      unwrap(
        await api.DELETE("/api/v1/chat/messages/{message_id}", {
          params: { path: { message_id: message.id } },
        }),
      ),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: CHAT_KEY }),
  });
  const toTodo = useMutation({
    mutationFn: async () =>
      unwrap(
        await api.POST("/api/v1/todos", {
          body: {
            title: (message.body ?? "").slice(0, 200),
            event_id: eventId,
            notes: `Del chat, de ${message.author_name}`,
          },
        }),
      ),
    onSuccess: async () => {
      setSaved(true);
      setOpen(false);
      await queryClient.invalidateQueries({ queryKey: TODOS_KEY });
    },
  });
  const mine = message.mine;
  return (
    <li
      className={cn("flex flex-col gap-1", mine ? "items-end" : "items-start")}
    >
      <button
        type="button"
        onClick={() =>
          message.body !== null &&
          (message.body !== "" || message.can_delete) &&
          setOpen((v) => !v)
        }
        aria-expanded={open}
        className={cn(
          "max-w-[85%] rounded-2xl px-3.5 py-2 text-left text-[15px] leading-snug whitespace-pre-wrap break-words",
          mine
            ? "rounded-br-md bg-brand text-white"
            : "rounded-bl-md border border-line bg-surface text-ink",
        )}
      >
        {mine ? null : (
          <span className="mb-0.5 block text-xs font-bold text-accent">
            {message.author_name}
          </span>
        )}
        {message.has_photo ? (
          // eslint-disable-next-line @next/next/no-img-element -- foto del chat, servida por la API con la sesión
          <img
            src={`/api/v1/chat/messages/${message.id}/photo`}
            alt={`Foto de ${message.author_name}`}
            loading="lazy"
            className="mb-1 max-h-72 w-full rounded-xl object-cover"
          />
        ) : null}
        {message.body === "" ? null : <Body message={message} />}
        <span
          className={cn(
            "mt-0.5 block text-right text-[11px]",
            mine ? "text-white/70" : "text-ink-muted",
          )}
        >
          {when(message.created_at)}
        </span>
      </button>
      {message.has_audio ? (
        <audio
          controls
          preload="none"
          src={`/api/v1/chat/messages/${message.id}/audio`}
          aria-label={`Nota de voz de ${message.author_name}`}
          className="h-10 w-64 max-w-[85%]"
        />
      ) : null}
      {message.has_photo ? (
        <a
          href={`/api/v1/chat/messages/${message.id}/photo`}
          target="_blank"
          rel="noopener"
          className="text-xs text-accent"
        >
          Ver foto completa
        </a>
      ) : null}
      {open ? (
        <div className="flex gap-1">
          {message.body ? (
            <button
              type="button"
              onClick={() => toTodo.mutate()}
              disabled={toTodo.isPending}
              className="inline-flex h-9 items-center gap-1.5 rounded-full border border-line bg-surface px-3 text-sm font-semibold text-ink"
            >
              <ListTodo className="size-4" aria-hidden /> A pendientes
            </button>
          ) : null}
          {message.can_delete ? (
            <button
              type="button"
              onClick={() => remove.mutate()}
              disabled={remove.isPending}
              className="inline-flex h-9 items-center gap-1.5 rounded-full border border-line bg-surface px-3 text-sm font-semibold text-danger"
            >
              <Trash2 className="size-4" aria-hidden /> Borrar
            </button>
          ) : null}
        </div>
      ) : null}
      {saved ? (
        <span className="text-xs font-semibold text-success">
          Anotado en Pendientes
        </span>
      ) : null}
      {toTodo.isError || remove.isError ? (
        <span className="text-xs text-danger">
          {errorMessage(toTodo.error ?? remove.error)}
        </span>
      ) : null}
    </li>
  );
}

const MENTION = /(^|\s)@([\p{L}\p{N}_.-]*)$/u;

function Composer({ eventId }: { eventId: string | null }) {
  const queryClient = useQueryClient();
  const [text, setText] = useState("");
  const [picked, setPicked] = useState<Person[]>([]);
  const [photo, setPhoto] = useState<File | null>(null);
  const [audio, setAudio] = useState<Blob | null>(null);
  const [recording, setRecording] = useState(false);
  const area = useRef<HTMLTextAreaElement>(null);
  const fileInput = useRef<HTMLInputElement>(null);
  const preview = useMemo(
    () => (photo ? URL.createObjectURL(photo) : null),
    [photo],
  );
  useEffect(
    () => () => (preview ? URL.revokeObjectURL(preview) : undefined),
    [preview],
  );
  const ready = Boolean(text.trim() || photo || audio);
  const people = useQuery({
    queryKey: [...CHAT_KEY, "people", eventId ?? "general"],
    queryFn: async () =>
      unwrap(
        await api.GET("/api/v1/chat/people", {
          params: { query: { event_id: eventId } },
        }),
      ),
    staleTime: 5 * 60_000,
  });
  const match = MENTION.exec(text);
  const query = match ? match[2].toLowerCase() : null;
  const options =
    query === null
      ? []
      : (people.data ?? [])
          .filter((p) => p.name.toLowerCase().includes(query))
          .slice(0, 6);
  const send = useMutation({
    mutationFn: async () => {
      const mentions = picked
        .filter((p) => text.includes(`@${p.name}`))
        .map((p) => p.user_id);
      let photoIn: Schemas["PhotoIn"] | null = null;
      if (photo) {
        const blob = await shrinkImage(photo, {
          maxSide: 1600,
          minBytes: 300 * 1024,
        });
        photoIn = {
          filename: uploadName(photo.name, blob),
          file_base64: await toBase64(blob),
        };
      }
      const audioIn = audio
        ? {
            filename: voiceFilename(audio.type),
            file_base64: await toBase64(audio),
          }
        : null;
      return unwrap(
        await api.POST("/api/v1/chat/messages", {
          body: {
            event_id: eventId,
            body: text.trim(),
            mentions,
            photo: photoIn,
            audio: audioIn,
          },
        }),
      );
    },
    onSuccess: async () => {
      setText("");
      setPicked([]);
      setPhoto(null);
      setAudio(null);
      setRecording(false);
      await queryClient.invalidateQueries({ queryKey: CHAT_KEY });
    },
  });
  const choose = (person: Person) => {
    setText((t) =>
      t.replace(MENTION, (_all, space: string) => `${space}@${person.name} `),
    );
    setPicked((list) =>
      list.some((p) => p.user_id === person.user_id) ? list : [...list, person],
    );
    area.current?.focus();
  };
  useEffect(() => {
    const el = area.current;
    if (!el) return;
    el.style.height = "auto";
    el.style.height = `${Math.min(el.scrollHeight, 160)}px`;
  }, [text]);
  return (
    <form
      aria-label="Escribir mensaje"
      className="relative flex flex-col gap-2 border-t border-line bg-surface p-3"
      onSubmit={(e) => {
        e.preventDefault();
        if (ready) send.mutate();
      }}
    >
      {options.length ? (
        <ul
          role="listbox"
          aria-label="Mencionar a"
          className="absolute inset-x-3 bottom-full mb-2 overflow-hidden rounded-xl border border-line bg-surface shadow-lg"
        >
          {options.map((p) => (
            <li key={p.user_id}>
              <button
                type="button"
                role="option"
                aria-selected={false}
                onClick={() => choose(p)}
                className="flex h-11 w-full items-center gap-2 px-3 text-left text-sm hover:bg-subtle"
              >
                <AtSign className="size-4 text-accent" aria-hidden /> {p.name}
              </button>
            </li>
          ))}
        </ul>
      ) : null}
      {send.isError ? (
        <Notice tone="error">{errorMessage(send.error)}</Notice>
      ) : null}
      {preview ? (
        <div className="relative w-fit">
          {/* eslint-disable-next-line @next/next/no-img-element -- vista previa local antes de mandar */}
          <img
            src={preview}
            alt="Foto para mandar"
            className="max-h-32 rounded-xl"
          />
          <button
            type="button"
            aria-label="Sacar la foto"
            onClick={() => setPhoto(null)}
            className="absolute -top-2 -right-2 flex size-8 items-center justify-center rounded-full bg-ink text-surface"
          >
            <X className="size-4" aria-hidden />
          </button>
        </div>
      ) : null}
      {recording || audio ? (
        <VoiceRecorder value={audio} onChange={setAudio} />
      ) : null}
      <input
        ref={fileInput}
        type="file"
        accept="image/*"
        hidden
        aria-label="Elegir foto"
        onChange={(e) => {
          setPhoto(e.currentTarget.files?.[0] ?? null);
          e.currentTarget.value = "";
        }}
      />
      <div className="flex items-end gap-2">
        <button
          type="button"
          aria-label="Mandar una foto"
          onClick={() => fileInput.current?.click()}
          className="flex size-11 shrink-0 items-center justify-center rounded-full text-ink-muted hover:bg-subtle hover:text-ink"
        >
          <Camera className="size-5" aria-hidden />
        </button>
        <button
          type="button"
          aria-label="Grabar nota de voz"
          aria-pressed={recording}
          onClick={() => setRecording((v) => !v || Boolean(audio))}
          className={cn(
            "flex size-11 shrink-0 items-center justify-center rounded-full hover:bg-subtle",
            recording ? "text-magenta" : "text-ink-muted hover:text-ink",
          )}
        >
          <Mic className="size-5" aria-hidden />
        </button>
        <textarea
          ref={area}
          value={text}
          rows={1}
          maxLength={4000}
          aria-label="Mensaje"
          placeholder="Escribí… (con @ avisás a alguien)"
          onChange={(e) => setText(e.currentTarget.value)}
          onKeyDown={(e) => {
            // En la compu, Enter manda y Shift+Enter baja de línea; en el teléfono, el botón.
            if (
              e.key === "Enter" &&
              !e.shiftKey &&
              !window.matchMedia("(pointer: coarse)").matches
            ) {
              e.preventDefault();
              if (options.length) choose(options[0]);
              else if (ready) send.mutate();
            }
          }}
          className="max-h-40 min-h-11 min-w-0 flex-1 resize-none rounded-2xl border border-line bg-surface px-3.5 py-2.5 text-base"
        />
        <button
          type="submit"
          aria-label="Enviar"
          disabled={!ready || send.isPending}
          className="flex size-11 shrink-0 items-center justify-center rounded-full bg-brand text-white disabled:opacity-40"
        >
          <Send className="size-5" aria-hidden />
        </button>
      </div>
    </form>
  );
}

/** Un chat: los mensajes (se actualizan solos mientras está a la vista) y para escribir. */
export function ChatThread({
  eventId,
  className,
}: {
  eventId: string | null;
  className?: string;
}) {
  const queryClient = useQueryClient();
  const messages = useInfiniteQuery({
    queryKey: messagesKey(eventId),
    initialPageParam: null as string | null,
    queryFn: async ({ pageParam }) =>
      unwrap(
        await api.GET("/api/v1/chat/messages", {
          params: { query: { event_id: eventId, before: pageParam } },
        }),
      ),
    getNextPageParam: (page) =>
      page.has_more ? (page.items[0]?.id ?? null) : null,
    refetchInterval: 4_000,
    refetchOnWindowFocus: true,
  });
  const items = useMemo(
    () => [...(messages.data?.pages ?? [])].reverse().flatMap((p) => p.items),
    [messages.data],
  );
  const lastId = items.at(-1)?.id;
  const list = useRef<HTMLDivElement>(null);
  const stick = useRef(true);

  // Al llegar mensajes nuevos: quedan leídos y, si se estaba abajo de todo, se baja.
  useEffect(() => {
    if (!lastId) return;
    void api
      .POST("/api/v1/chat/read", { body: { event_id: eventId } })
      .then(() => queryClient.invalidateQueries({ queryKey: channelsKey }));
    const el = list.current;
    if (el && stick.current) el.scrollTop = el.scrollHeight;
  }, [lastId, eventId, queryClient]);

  return (
    <section
      aria-label="Chat"
      className={cn(
        "flex min-h-0 flex-col overflow-hidden rounded-2xl border border-line bg-subtle/40",
        className,
      )}
    >
      <div
        ref={list}
        onScroll={(e) => {
          const el = e.currentTarget;
          stick.current = el.scrollHeight - el.scrollTop - el.clientHeight < 80;
        }}
        className="min-h-0 flex-1 overflow-y-auto px-3 py-4"
      >
        {messages.hasNextPage ? (
          <button
            type="button"
            onClick={() => {
              stick.current = false;
              void messages.fetchNextPage();
            }}
            className="mx-auto mb-3 block rounded-full border border-line bg-surface px-3 py-1 text-sm text-ink-muted"
          >
            Ver mensajes anteriores
          </button>
        ) : null}
        {messages.isPending ? (
          <p className="text-center text-sm text-ink-muted">Cargando…</p>
        ) : null}
        {messages.isError ? (
          <Notice tone="error">{errorMessage(messages.error)}</Notice>
        ) : null}
        {messages.data && !items.length ? (
          <p className="py-10 text-center text-sm text-ink-muted">
            Todavía no hay mensajes. Arrancá la charla: con @ le llega un aviso
            a quien nombres.
          </p>
        ) : null}
        <ul className="flex flex-col gap-2.5">
          {items.map((m) => (
            <Bubble key={m.id} message={m} eventId={eventId} />
          ))}
        </ul>
      </div>
      <Composer eventId={eventId} />
    </section>
  );
}

function ChannelRow({
  channel,
  active,
}: {
  channel: Channel;
  active: boolean;
}) {
  const key = channel.event_id ?? "general";
  return (
    <li>
      <Link
        href={`/chat?canal=${key}`}
        aria-current={active ? "page" : undefined}
        className={cn(
          "flex items-center gap-3 rounded-xl px-3 py-3",
          active ? "bg-brand/[0.08]" : "hover:bg-subtle",
        )}
      >
        <span className="flex size-10 shrink-0 items-center justify-center rounded-full bg-fill text-sm font-bold text-white">
          {channel.number ? (
            `#${channel.number}`
          ) : (
            <MessagesSquare className="size-5" aria-hidden />
          )}
        </span>
        <span className="min-w-0 flex-1">
          <span
            className={cn(
              "block truncate",
              channel.unread ? "font-bold" : "font-semibold",
            )}
          >
            {channel.name}
          </span>
          <span className="block truncate text-sm text-ink-muted">
            {channel.last
              ? `${channel.last.author_name}: ${channel.last.body ?? "mensaje borrado"}`
              : "Sin mensajes todavía"}
          </span>
        </span>
        {channel.unread ? (
          <span
            className={cn(
              "flex h-6 min-w-6 items-center justify-center rounded-full px-1.5 text-xs font-bold text-white",
              channel.mentioned ? "bg-danger-fill" : "bg-magenta",
            )}
            aria-label={`${channel.unread} sin leer${channel.mentioned ? ", te mencionaron" : ""}`}
          >
            {channel.mentioned
              ? "@"
              : channel.unread > 98
                ? "99+"
                : channel.unread}
          </span>
        ) : null}
      </Link>
    </li>
  );
}

/** La pantalla de chats: la lista y, al elegir uno, la charla (en la compu, las dos juntas). */
export function ChatPage() {
  const router = useRouter();
  const params = useSearchParams();
  const canal = params.get("canal");
  const channels = useChannels();
  const list = channels.data?.channels ?? [];
  const selected = canal
    ? (list.find((c) => (c.event_id ?? "general") === canal) ?? null)
    : null;
  const eventId = canal && canal !== "general" ? canal : null;
  const title = selected
    ? selected.number
      ? `#${selected.number} ${selected.name}`
      : selected.name
    : canal === "general"
      ? "Equipo"
      : "Chat";

  return (
    <div className="flex flex-col gap-4">
      <header className={cn("flex items-center gap-2", canal && "lg:hidden")}>
        {canal ? (
          <button
            type="button"
            aria-label="Volver a los chats"
            onClick={() => router.push("/chat")}
            className="-ml-2 flex size-10 items-center justify-center rounded-full hover:bg-subtle lg:hidden"
          >
            <ArrowLeft className="size-5" aria-hidden />
          </button>
        ) : null}
        <h1 className="truncate text-2xl font-bold tracking-tight">
          {canal ? title : "Chat"}
        </h1>
      </header>
      {channels.isError ? (
        <Notice tone="error">{errorMessage(channels.error)}</Notice>
      ) : null}
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-[18rem_minmax(0,1fr)]">
        <nav aria-label="Chats" className={cn("min-w-0", canal && "hidden lg:block")}>
          {channels.isPending ? (
            <p className="text-sm text-ink-muted">Cargando…</p>
          ) : null}
          {channels.data && !list.length ? (
            <p className="text-sm text-ink-muted">
              Cuando tengas algo asignado en un evento, vas a ver su chat acá.
            </p>
          ) : null}
          <ul className="flex flex-col gap-0.5">
            {list.map((c) => (
              <ChannelRow
                key={c.event_id ?? "general"}
                channel={c}
                active={(c.event_id ?? "general") === canal}
              />
            ))}
          </ul>
        </nav>
        {canal ? (
          <div className="flex min-w-0 flex-col gap-2">
            <h2 className="hidden truncate text-lg font-bold lg:block">
              {title}
            </h2>
            <ChatThread
              key={canal}
              eventId={eventId}
              className="h-[calc(100dvh-14rem)] lg:h-[calc(100dvh-10rem)]"
            />
          </div>
        ) : (
          <p className="hidden items-center justify-center rounded-2xl border border-dashed border-line text-sm text-ink-muted lg:flex">
            Elegí un chat de la lista.
          </p>
        )}
      </div>
    </div>
  );
}
