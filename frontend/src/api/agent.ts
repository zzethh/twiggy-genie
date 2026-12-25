import { ApiError, apiUrl, authHeader, api, errorFrom } from "./client";
import type { AgentResponse } from "../types";

export type StreamEvent = { event: string; data: any };

/** Parses server-sent events out of a byte stream. Comment lines (heartbeats) are skipped. */
export async function* readEvents(stream: ReadableStream<Uint8Array>): AsyncGenerator<StreamEvent> {
  const reader = stream.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  try {
    for (;;) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      let cut: number;
      while ((cut = buffer.indexOf("\n\n")) >= 0) {
        const block = buffer.slice(0, cut);
        buffer = buffer.slice(cut + 2);
        let event = "message", data = "";
        for (const line of block.split("\n")) {
          if (line.startsWith("event: ")) event = line.slice(7);
          else if (line.startsWith("data: ")) data += line.slice(6);
        }
        if (data) {
          try { yield { event, data: JSON.parse(data) }; } catch { /* a malformed frame is dropped, never rendered */ }
        }
      }
    }
  } finally {
    reader.releaseLock();
  }
}

/** The connection ended after the server accepted the request: the outcome is unknown, so nothing may be resent. */
export class StreamInterrupted extends Error {
  constructor(public requestId: string | null, public sessionId: string | null, public accepted: boolean) {
    super("The connection was interrupted.");
  }
}
export class StreamFailed extends Error {
  constructor(public code: string, message: string, public requestId: string | null) { super(message); }
}

export type StreamHandlers = { onAccepted?: (a: { request_id: string; session_id: string }) => void; onStatus?: (message: string) => void };

export async function streamChat(message: string, sessionId: string | null, handlers: StreamHandlers = {}, signal?: AbortSignal): Promise<AgentResponse> {
  let accepted: { request_id: string; session_id: string } | null = null;
  let res: Response;
  try {
    res = await fetch(apiUrl("/agent/chat/stream"), {
      method: "POST", signal, headers: { ...authHeader(), "Content-Type": "application/json", Accept: "text/event-stream" },
      body: JSON.stringify({ message, session_id: sessionId }),
    });
  } catch {
    throw new ApiError(0, "NETWORK", "Can't reach the server. Check your connection.");
  }
  if (!res.ok) throw await errorFrom(res);
  if (!res.body) throw new ApiError(0, "NETWORK", "This browser can't read streamed replies.");
  let result: AgentResponse | null = null;
  try {
    for await (const { event, data } of readEvents(res.body)) {
      if (event === "accepted") { accepted = data; handlers.onAccepted?.(data); }
      else if (event === "status") handlers.onStatus?.(data.message);
      else if (event === "result") result = data.response as AgentResponse;
      else if (event === "error") throw new StreamFailed(data.code, data.message, data.request_id ?? accepted?.request_id ?? null);
    }
  } catch (e) {
    if (e instanceof StreamFailed) throw e;
    throw new StreamInterrupted(accepted?.request_id ?? null, accepted?.session_id ?? sessionId, accepted !== null);
  }
  if (!result) throw new StreamInterrupted(accepted?.request_id ?? null, accepted?.session_id ?? sessionId, accepted !== null);
  return result;
}

/** Newest reply of a conversation: how the UI recovers after a dropped stream. Read-only. */
export const latestReply = (sessionId: string) => api<AgentResponse | null>(`/agent/sessions/${sessionId}/latest`);
