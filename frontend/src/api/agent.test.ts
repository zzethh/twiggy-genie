import { ApiError, setToken } from "./client";
import { StreamFailed, StreamInterrupted, readEvents, streamChat } from "./agent";

const enc = new TextEncoder();
const bytes = (chunks: string[]) => new ReadableStream<Uint8Array>({ start(c) { chunks.forEach((x) => c.enqueue(enc.encode(x))); c.close(); } });
const collect = async (s: ReadableStream<Uint8Array>) => { const out = []; for await (const e of readEvents(s)) out.push(e); return out; };
const frame = (event: string, data: unknown) => `event: ${event}\ndata: ${JSON.stringify(data)}\n\n`;

afterEach(() => { vi.unstubAllGlobals(); setToken(null); });

test("parses events even when frames are split across chunks, skipping heartbeats and junk", async () => {
  const whole = frame("accepted", { request_id: "r" }) + ": heartbeat\n\n" + "event: status\ndata: {not json}\n\n" + frame("done", { request_id: "r" });
  for (const size of [1, 7, 1000]) {
    const chunks = whole.match(new RegExp(`[\\s\\S]{1,${size}}`, "g"))!;
    expect((await collect(bytes(chunks))).map((e) => e.event)).toEqual(["accepted", "done"]);
  }
});

function mockFetch(body: ReadableStream<Uint8Array> | null, init: { ok?: boolean; status?: number; json?: unknown } = {}) {
  const fn = vi.fn(async () => ({ ok: init.ok ?? true, status: init.status ?? 200, body, json: async () => init.json }) as unknown as Response);
  vi.stubGlobal("fetch", fn);
  return fn;
}
const response = { session_id: "s", request_id: "r", message: "hi" };

test("returns the final result and reports accepted and progress in order", async () => {
  setToken("tg_secret");
  const fetchFn = mockFetch(bytes([frame("accepted", { request_id: "r", session_id: "s" }), frame("status", { message: "Checking restaurants..." }), frame("result", { response }), frame("done", {})]));
  const seen: string[] = [];
  const out = await streamChat("hello", null, { onAccepted: () => seen.push("accepted"), onStatus: (m) => seen.push(m) });
  expect(out).toMatchObject(response);
  expect(seen).toEqual(["accepted", "Checking restaurants..."]);
  const [url, init] = fetchFn.mock.calls[0] as unknown as [string, RequestInit];
  expect(url).toBe("/api/agent/chat/stream");
  expect((init.headers as Record<string, string>).Authorization).toBe("Bearer tg_secret");
  expect(url).not.toContain("tg_secret");
});

test("an error event becomes StreamFailed", async () => {
  mockFetch(bytes([frame("accepted", { request_id: "r", session_id: "s" }), frame("error", { code: "INTERNAL_ERROR", message: "Nothing was ordered.", request_id: "r" })]));
  const err = await streamChat("x", null).catch((e) => e);
  expect(err).toBeInstanceOf(StreamFailed);
  expect(err).toMatchObject({ code: "INTERNAL_ERROR", requestId: "r" });
});

test("a stream that ends without a result is an interruption that carries the request id", async () => {
  mockFetch(bytes([frame("accepted", { request_id: "r9", session_id: "s9" })]));
  const err = await streamChat("x", null).catch((e) => e);
  expect(err).toBeInstanceOf(StreamInterrupted);
  expect(err).toMatchObject({ requestId: "r9", sessionId: "s9", accepted: true });
});

test("a stream that dies before acceptance is marked not accepted", async () => {
  mockFetch(bytes([]));
  expect(await streamChat("x", null).catch((e) => e)).toMatchObject({ accepted: false });
});

test("HTTP errors keep the backend's code and retry hint", async () => {
  mockFetch(null, { ok: false, status: 429, json: { error: { code: "RATE_LIMITED", message: "Too many requests.", details: { retry_after_seconds: 12 } } } });
  const err = (await streamChat("x", null).catch((e) => e)) as ApiError;
  expect(err).toBeInstanceOf(ApiError);
  expect([err.code, err.retryAfter]).toEqual(["RATE_LIMITED", 12]);
});

test("network failure is a friendly ApiError", async () => {
  vi.stubGlobal("fetch", vi.fn(async () => { throw new TypeError("failed"); }));
  expect(await streamChat("x", null).catch((e) => e)).toMatchObject({ code: "NETWORK" });
});
