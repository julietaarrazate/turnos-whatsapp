import { beforeEach, describe, expect, it } from "vitest";

import { clearOutbox, enqueue, flush, pending } from "./outbox";

const item = (id: string) => ({ id, path: "/api/v1/x", body: { a: id }, label: id });

describe("outbox", () => {
  beforeEach(async () => {
    await clearOutbox();
  });

  it("no duplica y manda en orden con su clave", async () => {
    await enqueue(item("a"));
    await enqueue(item("a"));
    await enqueue(item("b"));
    const keys: string[] = [];
    const sent = await flush(async (i) => {
      keys.push(i.id);
      return new Response("{}", { status: 201 });
    });
    expect(sent).toBe(2);
    expect(keys).toEqual(["a", "b"]);
    expect(await pending()).toEqual([]);
  });

  it("sin red corta y deja todo para después", async () => {
    await enqueue(item("a"));
    await enqueue(item("b"));
    const sent = await flush(async () => {
      throw new TypeError("Failed to fetch");
    });
    expect(sent).toBe(0);
    expect((await pending()).map((i) => i.id)).toEqual(["a", "b"]);
  });

  it("un rechazo del servidor queda marcado y no frena al resto", async () => {
    await enqueue(item("a"));
    await enqueue(item("b"));
    const sent = await flush(async (i) =>
      i.id === "a" ? new Response(JSON.stringify({ detail: "Evento cerrado" }), { status: 409 }) : new Response("{}", { status: 201 }),
    );
    expect(sent).toBe(1);
    const left = await pending();
    expect(left).toHaveLength(1);
    expect(left[0]).toMatchObject({ id: "a", error: "Evento cerrado" });
  });

  it("sesión vencida o servidor caído: corta sin marcar error", async () => {
    await enqueue(item("a"));
    await flush(async () => new Response("", { status: 401 }));
    expect((await pending())[0].error).toBeUndefined();
  });
});
