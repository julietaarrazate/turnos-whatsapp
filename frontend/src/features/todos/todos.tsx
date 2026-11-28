"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { BellRing, Check, ChevronRight, Flag, Trash2 } from "lucide-react";
import Link from "next/link";
import { useEffect, useState } from "react";

import { Button } from "@/components/ui/button";
import { Notice } from "@/components/ui/notice";
import { currentSubscription, enablePush, pushSupport } from "@/features/account/push";
import { useSession } from "@/features/auth/session";
import { EVENTS_KEY } from "@/features/budgets/keys";
import { dashboardQuery, systemAlerts, thisMonth } from "@/features/dashboard/dashboard";
import { MY_WORK_KEY, PieceCard } from "@/features/my-work/my-work";
import { api, errorMessage, unwrap } from "@/lib/api/client";
import type { Schemas } from "@/lib/api/types";
import { cn } from "@/lib/cn";
import { formatDay, todayInArgentina } from "@/lib/format/date";
import { LIVE } from "@/lib/live";

type Todo = Schemas["TodoItem"];
type Priority = Schemas["Priority"];
type MyTask = Schemas["MyTask"];

export const TODOS_KEY = ["todos"] as const;

const PRIORITY: Record<Priority, { label: string; dot: string; text: string }> = {
  URGENT: { label: "Urgente", dot: "bg-danger-fill", text: "text-danger" },
  HIGH: { label: "Importante", dot: "bg-warning", text: "text-warning" },
  NORMAL: { label: "Normal", dot: "bg-line", text: "text-ink-muted" },
};
const PRIORITIES: Priority[] = ["NORMAL", "HIGH", "URGENT"];

function addDays(iso: string, days: number): string {
  const d = new Date(`${iso}T12:00:00Z`);
  d.setUTCDate(d.getUTCDate() + days);
  return d.toISOString().slice(0, 10);
}

/** Domingo de esta semana (la semana termina el domingo). */
function endOfWeek(today: string): string {
  const day = new Date(`${today}T12:00:00Z`).getUTCDay(); // 0 = domingo
  return addDays(today, day === 0 ? 0 : 7 - day);
}

type When = "none" | "today" | "tomorrow" | "week";
const WHEN: { value: When; label: string }[] = [
  { value: "today", label: "Hoy" },
  { value: "tomorrow", label: "Mañana" },
  { value: "week", label: "Esta semana" },
  { value: "none", label: "Sin fecha" },
];

function dueFor(when: When, today: string): string | null {
  if (when === "today") return today;
  if (when === "tomorrow") return addDays(today, 1);
  if (when === "week") return endOfWeek(today);
  return null;
}

/** Un renglón de la lista: pendiente suelto o tarea de un evento asignada a mí. */
interface Row {
  key: string;
  title: string;
  due: string | null;
  late: boolean;
  priority: Priority;
  done: boolean;
  meta: string[];
  todo?: Todo;
  task?: MyTask;
}

const BUCKETS = ["Atrasado", "Hoy", "Esta semana", "Más adelante", "Sin fecha"] as const;
type Bucket = (typeof BUCKETS)[number];

function bucketOf(row: Row, today: string): Bucket {
  if (row.late) return "Atrasado";
  if (!row.due) return "Sin fecha";
  if (row.due <= today) return "Hoy";
  if (row.due <= endOfWeek(today)) return "Esta semana";
  return "Más adelante";
}

const RANK: Record<Priority, number> = { URGENT: 0, HIGH: 1, NORMAL: 2 };

function sortRows(rows: Row[]): Row[] {
  return [...rows].sort((a, b) => RANK[a.priority] - RANK[b.priority] || (a.due ?? "9").localeCompare(b.due ?? "9"));
}

function useInvalidate() {
  const queryClient = useQueryClient();
  return () =>
    Promise.all([
      queryClient.invalidateQueries({ queryKey: TODOS_KEY }),
      queryClient.invalidateQueries({ queryKey: MY_WORK_KEY }),
      queryClient.invalidateQueries({ queryKey: EVENTS_KEY }),
      queryClient.invalidateQueries({ queryKey: ["dashboard"] }),
    ]);
}

function QuickAdd() {
  const { me, can } = useSession();
  const office = can("org.view");
  const invalidate = useInvalidate();
  const [title, setTitle] = useState("");
  const [when, setWhen] = useState<When>("today");
  const [priority, setPriority] = useState<Priority>("NORMAL");
  const [assignee, setAssignee] = useState("");
  const [eventId, setEventId] = useState("");
  const members = useQuery({
    queryKey: ["members", "active"],
    queryFn: async () => unwrap(await api.GET("/api/v1/members")),
    enabled: can("members.view"),
  });
  const events = useQuery({
    queryKey: [...EVENTS_KEY, "list", "", 0],
    queryFn: async () =>
      unwrap(
        await api.GET("/api/v1/events", {
          params: { query: { status: ["LEAD", "QUOTING", "SENT", "NEGOTIATION", "APPROVED", "IN_PRODUCTION"] } },
        }),
      ),
    enabled: office,
  });
  const add = useMutation({
    mutationFn: async () =>
      unwrap(
        await api.POST("/api/v1/todos", {
          body: {
            title: title.trim(),
            priority,
            due_date: dueFor(when, todayInArgentina()),
            assignee_user_id: assignee || null,
            event_id: eventId || null,
          },
        }),
      ),
    onSuccess: async () => {
      setTitle("");
      setPriority("NORMAL");
      await invalidate();
    },
  });
  const chip = (on: boolean) =>
    cn("h-9 rounded-full border px-3 text-sm font-semibold", on ? "border-brand bg-brand/[0.08] text-brand" : "border-line text-ink-muted");
  const teammates = (members.data ?? []).filter((m) => m.status === "ACTIVE" && m.user_id !== me.user.id);
  return (
    <form
      aria-label="Anotar pendiente"
      className="flex flex-col gap-3 rounded-2xl border border-line bg-surface p-4"
      onSubmit={(e) => {
        e.preventDefault();
        if (title.trim()) add.mutate();
      }}
    >
      <div className="flex gap-2">
        <input
          value={title}
          onChange={(e) => setTitle(e.currentTarget.value)}
          aria-label="Qué hay que hacer"
          placeholder="Anotá algo para no olvidarte…"
          maxLength={200}
          className="h-12 min-w-0 flex-1 rounded-xl border border-line bg-surface px-3 text-base"
        />
        <Button type="submit" loading={add.isPending} disabled={!title.trim()} className="h-12">
          Anotar
        </Button>
      </div>
      <div role="group" aria-label="Para cuándo" className="flex flex-wrap gap-2">
        {WHEN.map((w) => (
          <button key={w.value} type="button" aria-pressed={when === w.value} onClick={() => setWhen(w.value)} className={chip(when === w.value)}>
            {w.label}
          </button>
        ))}
      </div>
      <div role="group" aria-label="Prioridad" className="flex flex-wrap gap-2">
        {PRIORITIES.map((p) => (
          <button key={p} type="button" aria-pressed={priority === p} onClick={() => setPriority(p)} className={chip(priority === p)}>
            <span className={cn("mr-1.5 inline-block size-2 rounded-full", PRIORITY[p].dot)} aria-hidden />
            {PRIORITY[p].label}
          </button>
        ))}
      </div>
      {office ? (
        <div className="grid gap-2 sm:grid-cols-2">
          {teammates.length ? (
            <label className="flex flex-col gap-1 text-xs font-semibold text-ink-muted">
              Para
              <select value={assignee} onChange={(e) => setAssignee(e.currentTarget.value)} className="h-10 rounded-xl border border-line bg-surface px-2 text-sm text-ink">
                <option value="">Para mí</option>
                {teammates.map((m) => (
                  <option key={m.user_id} value={m.user_id}>
                    {m.name}
                  </option>
                ))}
              </select>
            </label>
          ) : null}
          <label className="flex flex-col gap-1 text-xs font-semibold text-ink-muted">
            Evento (opcional)
            <select value={eventId} onChange={(e) => setEventId(e.currentTarget.value)} className="h-10 rounded-xl border border-line bg-surface px-2 text-sm text-ink">
              <option value="">Sin evento</option>
              {(events.data?.items ?? []).map((ev) => (
                <option key={ev.id} value={ev.id}>
                  #{ev.number} {ev.name}
                </option>
              ))}
            </select>
          </label>
        </div>
      ) : null}
      {add.isError ? <Notice tone="error">{errorMessage(add.error)}</Notice> : null}
    </form>
  );
}

function TodoEditor({ todo, onDone }: { todo: Todo; onDone: () => void }) {
  const { me } = useSession();
  const invalidate = useInvalidate();
  const save = useMutation({
    mutationFn: async (body: Schemas["TodoUpdate"]) =>
      unwrap(await api.PATCH("/api/v1/todos/{todo_id}", { params: { path: { todo_id: todo.id } }, body })),
    onSuccess: () => invalidate(),
  });
  const remove = useMutation({
    mutationFn: async () => unwrap(await api.DELETE("/api/v1/todos/{todo_id}", { params: { path: { todo_id: todo.id } } })),
    onSuccess: async () => {
      await invalidate();
      onDone();
    },
  });
  return (
    <div className="flex flex-col gap-3 border-t border-line px-3 pt-3 pb-1">
      <div role="group" aria-label={`Prioridad de ${todo.title}`} className="flex flex-wrap gap-2">
        {PRIORITIES.map((p) => (
          <button
            key={p}
            type="button"
            aria-pressed={todo.priority === p}
            onClick={() => save.mutate({ priority: p })}
            className={cn(
              "h-9 rounded-full border px-3 text-sm font-semibold",
              todo.priority === p ? "border-brand bg-brand/[0.08] text-brand" : "border-line text-ink-muted",
            )}
          >
            {PRIORITY[p].label}
          </button>
        ))}
      </div>
      <div className="flex flex-wrap items-end gap-2">
        <label className="flex flex-col gap-1 text-xs font-semibold text-ink-muted">
          Fecha
          <input
            type="date"
            defaultValue={todo.due_date ?? ""}
            onChange={(e) => save.mutate({ due_date: e.currentTarget.value || null })}
            className="h-10 rounded-xl border border-line bg-surface px-2 text-sm text-ink"
          />
        </label>
        {todo.created_by === me.user.id ? (
          <Button type="button" variant="ghost" size="sm" loading={remove.isPending} onClick={() => remove.mutate()} className="ml-auto text-danger">
            <Trash2 className="size-4" aria-hidden /> Borrar
          </Button>
        ) : null}
      </div>
      {save.isError || remove.isError ? <Notice tone="error">{errorMessage(save.error ?? remove.error)}</Notice> : null}
    </div>
  );
}

function RowItem({ row }: { row: Row }) {
  const [open, setOpen] = useState(false);
  const invalidate = useInvalidate();
  const check = useMutation({
    mutationFn: async (done: boolean) => {
      if (row.todo) {
        return unwrap(await api.PATCH("/api/v1/todos/{todo_id}", { params: { path: { todo_id: row.todo.id } }, body: { done } }));
      }
      return unwrap(
        await api.PATCH("/api/v1/my-work/tasks/{task_id}", {
          params: { path: { task_id: row.task!.id } },
          body: { status: done ? "DONE" : "TODO" },
        }),
      );
    },
    onSettled: () => invalidate(),
  });
  // Optimista: el tilde se ve al instante.
  const done = check.isPending && check.variables !== undefined ? check.variables : row.done;
  const p = PRIORITY[row.priority];
  return (
    <li className={cn("rounded-2xl border bg-surface", row.priority === "URGENT" && !done ? "border-danger/40" : "border-line")}>
      <div className="flex items-start gap-3 p-3">
        <button
          type="button"
          aria-label={done ? `Desmarcar: ${row.title}` : `Marcar hecho: ${row.title}`}
          aria-pressed={done}
          disabled={check.isPending}
          onClick={() => check.mutate(!done)}
          className={cn(
            "mt-0.5 flex size-7 shrink-0 items-center justify-center rounded-full border-2",
            done ? "border-success bg-success text-white" : "border-ink-muted/50",
          )}
        >
          {done ? <Check className="size-4" aria-hidden /> : null}
        </button>
        <button type="button" className="min-w-0 flex-1 text-left" onClick={() => row.todo && setOpen((v) => !v)} aria-expanded={row.todo ? open : undefined}>
          <span className={cn("block text-base leading-snug font-semibold", done && "text-ink-muted line-through")}>{row.title}</span>
          <span className="mt-0.5 flex flex-wrap items-center gap-x-2 gap-y-0.5 text-xs text-ink-muted">
            {row.priority !== "NORMAL" && !done ? (
              <span className={cn("inline-flex items-center gap-1 font-bold", p.text)}>
                <Flag className="size-3" aria-hidden /> {p.label}
              </span>
            ) : null}
            {row.due ? <span className={cn(row.late && !done && "font-bold text-danger")}>{row.late ? `Vencía ${formatDay(row.due)}` : formatDay(row.due)}</span> : null}
            {row.meta.map((m) => (
              <span key={m}>{m}</span>
            ))}
          </span>
        </button>
      </div>
      {open && row.todo ? <TodoEditor todo={row.todo} onDone={() => setOpen(false)} /> : null}
      {check.isError ? <div className="px-3 pb-3"><Notice tone="error">{errorMessage(check.error)}</Notice></div> : null}
    </li>
  );
}

/** Invita a activar los avisos: el resumen de la mañana y lo que te pasan llegan al teléfono. */
function RemindersOffer() {
  const [show, setShow] = useState(false);
  const [state, setState] = useState<"idle" | "busy" | "denied">("idle");
  useEffect(() => {
    let alive = true;
    if (pushSupport() !== "ok" || Notification.permission === "denied") return;
    void currentSubscription().then((sub) => alive && setShow(!sub));
    return () => {
      alive = false;
    };
  }, []);
  if (!show) return null;
  return (
    <div className="flex flex-wrap items-center gap-3 rounded-2xl border border-brand/30 bg-brand/[0.06] p-4">
      <BellRing className="size-6 shrink-0 text-brand" aria-hidden />
      <p className="min-w-0 flex-1 text-sm">
        <span className="font-semibold">Que Handie te avise.</span> Cada mañana, lo atrasado, lo de hoy y lo urgente; y cuando alguien te pasa algo.
      </p>
      <Button
        size="sm"
        loading={state === "busy"}
        onClick={() => {
          setState("busy");
          void enablePush()
            .then((r) => (r === "ok" ? setShow(false) : setState("denied")))
            .catch(() => setState("denied"));
        }}
      >
        Activar avisos
      </Button>
      {state === "denied" ? <p className="w-full text-xs text-danger">El teléfono no dio permiso. Podés activarlo desde la configuración del navegador.</p> : null}
    </div>
  );
}

export function Todos() {
  const { me, can } = useSession();
  const today = todayInArgentina();
  const todos = useQuery({ ...LIVE, queryKey: TODOS_KEY, queryFn: async () => unwrap(await api.GET("/api/v1/todos")) });
  const work = useQuery({ ...LIVE, queryKey: MY_WORK_KEY, queryFn: async () => unwrap(await api.GET("/api/v1/my-work")) });
  const dashboard = useQuery({ ...dashboardQuery(thisMonth()), enabled: can("dashboard.view") });

  if (todos.isPending || work.isPending) return <p className="text-sm text-ink-muted">Cargando…</p>;
  if (todos.isError) return <Notice tone="error">{errorMessage(todos.error)}</Notice>;
  if (work.isError) return <Notice tone="error">{errorMessage(work.error)}</Notice>;

  const rows: Row[] = [
    ...todos.data.map((t): Row => {
      const meta: string[] = [];
      if (t.event) meta.push(`#${t.event.number} ${t.event.name}`);
      if (t.assignee_user_id !== me.user.id) meta.push(`Para ${t.assignee_name}`);
      else if (t.created_by !== me.user.id) meta.push(`Te lo pasó ${t.created_by_name}`);
      return { key: `t-${t.id}`, title: t.title, due: t.due_date, late: t.late, priority: t.priority, done: t.done_at !== null, meta, todo: t };
    }),
    ...work.data.tasks.map(
      (task): Row => ({
        key: `w-${task.id}`,
        title: task.title,
        due: task.due_date,
        late: task.late,
        priority: "NORMAL",
        done: task.status === "DONE",
        meta: [`#${task.event.number} ${task.event.name}`],
        task,
      }),
    ),
  ];
  const open = rows.filter((r) => !r.done);
  const done = rows.filter((r) => r.done);
  const groups = BUCKETS.map((bucket) => ({ bucket, rows: sortRows(open.filter((r) => bucketOf(r, today) === bucket)) })).filter((g) => g.rows.length);
  const alerts = dashboard.data ? systemAlerts(dashboard.data.todo) : [];
  const late = groups.find((g) => g.bucket === "Atrasado")?.rows.length ?? 0;
  const urgent = open.filter((r) => r.priority === "URGENT").length;
  const pieces = work.data.pieces;

  return (
    <div className="flex flex-col gap-6">
      <header>
        <h1 className="text-2xl font-bold tracking-tight">Pendientes</h1>
        <p className={cn("mt-1 text-sm", late || urgent ? "font-bold text-danger" : "text-ink-muted")}>
          {open.length === 0 && alerts.length === 0 && pieces.length === 0
            ? "No tenés nada pendiente. ¡Todo al día!"
            : late
              ? `${late} ${late === 1 ? "atrasado" : "atrasados"}: arrancá por ahí.`
              : urgent
                ? `${urgent} ${urgent === 1 ? "urgente" : "urgentes"}.`
                : "Tildá lo que vas terminando."}
        </p>
      </header>

      <RemindersOffer />

      <QuickAdd />

      {alerts.length ? (
        <section aria-label="Lo que avisa el sistema" className="flex flex-col gap-2">
          <h2 className="font-semibold">Lo que avisa el sistema</h2>
          <ul className="divide-y divide-line rounded-2xl border border-line bg-surface">
            {alerts.map((a) => (
              <li key={a.text}>
                <Link href={a.href} className="flex items-center gap-3 px-4 py-3 text-sm hover:bg-subtle">
                  <span className={cn("size-2 shrink-0 rounded-full", a.urgent ? "bg-danger-fill" : "bg-warning")} aria-hidden />
                  <span className="min-w-0 flex-1">{a.text}</span>
                  <ChevronRight className="size-4 text-ink-muted" aria-hidden />
                </Link>
              </li>
            ))}
          </ul>
          <p className="text-xs text-ink-muted">Se van solos cuando se resuelven.</p>
        </section>
      ) : null}

      {groups.map((g) => (
        <section key={g.bucket} aria-label={g.bucket} className="flex flex-col gap-2">
          <h2 className={cn("font-semibold", g.bucket === "Atrasado" && "text-danger")}>
            {g.bucket} <span className="font-normal text-ink-muted">· {g.rows.length}</span>
          </h2>
          <ul className="flex flex-col gap-2">
            {g.rows.map((row) => (
              <RowItem key={row.key} row={row} />
            ))}
          </ul>
        </section>
      ))}

      {pieces.length ? (
        <section aria-label="Mis piezas" className="flex flex-col gap-2">
          <h2 className="font-semibold">
            Piezas <span className="font-normal text-ink-muted">· {pieces.length}</span>
          </h2>
          <ul className="flex flex-col gap-3">
            {pieces.map((piece) => (
              <PieceCard key={piece.id} piece={piece} />
            ))}
          </ul>
        </section>
      ) : null}

      {done.length ? (
        <section aria-label="Hecho" className="flex flex-col gap-2">
          <h2 className="font-semibold text-ink-muted">Hecho</h2>
          <ul className="flex flex-col gap-2">
            {done.map((row) => (
              <RowItem key={row.key} row={row} />
            ))}
          </ul>
        </section>
      ) : null}
    </div>
  );
}
