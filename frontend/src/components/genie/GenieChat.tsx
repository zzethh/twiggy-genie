import { LiveCart } from "../cart/LiveCart";
import { useCallback, useEffect, useRef, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { Send, Sparkles } from "lucide-react";
import { ApiError } from "../../api/client";
import { StreamFailed, StreamInterrupted, latestReply, streamChat } from "../../api/agent";
import { Button, Notice } from "../common/ui";
import { CartSummary, OrderPreviewCard, PlacedOrderCard, RecommendationCard, SecondConfirmation, ToolTrace, UnknownOutcome } from "./cards";
import type { AgentResponse } from "../../types";

type Msg =
  | { id: number; role: "user"; text: string }
  | { id: number; role: "assistant"; response: AgentResponse }
  | { id: number; role: "system"; tone: "error" | "warn"; text: string; retry?: string; recover?: { sessionId: string; requestId: string } };

type NewMsg = Msg extends infer M ? (M extends { id: number } ? Omit<M, "id"> : never) : never;

export const QUICK_PROMPTS = [
  "Find vegetarian meals under ₹250", "Show highly rated restaurants", "Find something less spicy", "Show dishes without peanuts", "Show cheaper options",
];
const IS_CONSENT = (t: string) => /^(yes|no)$/i.test(t.trim());

export function GenieChat({ onOpenOrders, injected }: { onOpenOrders: () => void; injected?: { id: number; text: string } | null }) {
  const [messages, setMessages] = useState<Msg[]>([]);
  const [draft, setDraft] = useState("");
  const [busy, setBusy] = useState(false);
  const [status, setStatus] = useState("");
  const sessionRef = useRef<string | null>(null);
  const idRef = useRef(0);
  const busyRef = useRef(false);
  const endRef = useRef<HTMLDivElement>(null);
  const listRef = useRef<HTMLDivElement>(null);
  const stick = useRef(true);
  const queries = useQueryClient();
  const nextId = () => ++idRef.current;

  const push = useCallback((m: NewMsg) => setMessages((all) => [...all, { ...m, id: nextId() } as Msg]), []);
  const sync = useCallback(() => { queries.invalidateQueries({ queryKey: ["cart"] }); queries.invalidateQueries({ queryKey: ["orders"] }); }, [queries]);

  const recover = useCallback(async (sessionId: string, requestId: string) => {
    setStatus("Checking what happened...");
    try {
      for (let i = 0; i < 8; i++) {
        const latest = await latestReply(sessionId);
        if (latest && latest.request_id === requestId) {
          push({ role: "assistant", response: latest });
          sync();
          return;
        }
        await new Promise((r) => setTimeout(r, 1000));
      }
      push({ role: "system", tone: "warn", text: "I lost the connection and can't tell whether that went through. Nothing was sent again. Check your orders before retrying.", recover: { sessionId, requestId } });
    } catch {
      push({ role: "system", tone: "warn", text: "I couldn't check what happened. Nothing was sent again. Check your orders before retrying.", recover: { sessionId, requestId } });
    } finally { setStatus(""); }
  }, [push, sync]);

  const send = useCallback(async (raw: string) => {
    const text = raw.trim();
    if (!text || busyRef.current) return; // one request at a time; the backend's own duplicate protection is what really guarantees safety
    busyRef.current = true;
    setBusy(true);
    stick.current = true;
    push({ role: "user", text });
    let accepted = false;
    let requestId: string | null = null;
    try {
      const response = await streamChat(text, sessionRef.current, {
        onAccepted: (a) => { accepted = true; requestId = a.request_id; sessionRef.current = a.session_id; },
        onStatus: setStatus,
      });
      sessionRef.current = response.session_id;
      push({ role: "assistant", response });
      sync();
    } catch (e) {
      if (e instanceof StreamInterrupted || (e instanceof StreamFailed && e.code === "STREAM_TIMEOUT")) {
        const id = requestId ?? (e instanceof StreamInterrupted ? e.requestId : null);
        if (accepted && sessionRef.current && id) await recover(sessionRef.current, id); // the server may have acted: look, never resend
        else push({ role: "system", tone: "error", text: "The connection dropped before the request was accepted.", retry: IS_CONSENT(text) ? undefined : text });
      } else if (e instanceof ApiError && e.code === "RATE_LIMITED") {
        push({ role: "system", tone: "warn", text: `You're sending messages too quickly. Try again in ${e.retryAfter ?? 30} seconds.` });
      } else if (e instanceof ApiError && e.code === "SESSION_NOT_FOUND") {
        sessionRef.current = null;
        push({ role: "system", tone: "warn", text: "That conversation is no longer available. Send your message again to start a new one.", retry: IS_CONSENT(text) ? undefined : text });
      } else if (e instanceof ApiError && e.status === 401) {
        /* AuthProvider shows the sign-in screen */
      } else {
        const safe = !accepted; // never accepted by the server means it never ran, so resending is safe
        push({ role: "system", tone: "error", text: e instanceof StreamFailed || e instanceof ApiError ? e.message : "Something went wrong.", retry: safe && !IS_CONSENT(text) ? text : undefined });
      }
    } finally {
      busyRef.current = false;
      setBusy(false);
      setStatus("");
    }
  }, [push, recover, sync]);

  useEffect(() => { if (injected) void send(injected.text); /* eslint-disable-next-line react-hooks/exhaustive-deps */ }, [injected?.id]);
  useEffect(() => { if (stick.current) endRef.current?.scrollIntoView({ block: "end" }); }, [messages, status]);

  const lastAssistant = [...messages].reverse().find((m) => m.role === "assistant") as Extract<Msg, { role: "assistant" }> | undefined;
  // The order that is waiting for an answer is the newest preview, as long as the newest reply says something is still pending.
  const waitingPreview = lastAssistant?.response.pending_confirmation ? [...messages].reverse().find((m) => m.role === "assistant" && m.response.order_preview) as Extract<Msg, { role: "assistant" }> | undefined : undefined;
  const lastRecs = [...messages].reverse().find((m) => m.role === "assistant" && m.response.recommendations.length > 0);

  return (
    <section aria-label="Genie assistant" className="flex h-full min-h-0 min-w-0 flex-col rounded-2xl border border-stone-200 bg-white shadow-sm">
      <header className="flex min-w-0 flex-wrap items-center gap-x-2 border-b border-stone-200 px-4 py-3">
        <Sparkles className="h-5 w-5 text-brand-700" aria-hidden="true" />
        <h2 className="font-semibold">Genie</h2>
        <span className="text-xs text-stone-600">checks your diet and allergies every time</span>
      </header>
      <LiveCart />
      <div ref={listRef} onScroll={() => { const el = listRef.current!; stick.current = el.scrollHeight - el.scrollTop - el.clientHeight < 80; }}
        className="min-h-0 flex-1 space-y-3 overflow-y-auto p-3" role="log" aria-live="polite" aria-label="Conversation">
        {messages.length === 0 && (
          <div className="space-y-2 rounded-xl bg-brand-50 p-4 text-sm text-stone-800">
            <p className="font-semibold">Hi, I'm Genie.</p>
            <p>Tell me what you feel like, for example "spicy vegetarian dinner under ₹300 that arrives in 30 minutes". I'll show you the order first and only place it after you say yes.</p>
          </div>
        )}
        {messages.map((m) => {
          if (m.role === "user") return <div key={m.id} className="ml-8 rounded-2xl rounded-br-sm bg-brand-700 p-3 text-sm text-white"><span className="sr-only">You said: </span>{m.text}</div>;
          if (m.role === "system") {
            return (
              <Notice key={m.id} tone={m.tone} action={m.retry ? <Button variant="secondary" disabled={busy} onClick={() => send(m.retry!)}>Try again</Button> : m.recover ? <Button variant="secondary" disabled={busy} onClick={() => recover(m.recover!.sessionId, m.recover!.requestId)}>Check again</Button> : undefined}>{m.text}</Notice>
            );
          }
          const r = m.response;
          const isLatest = lastAssistant?.id === m.id;
          const unknown = r.tool_calls.some((c) => c.tool === "place_order" && c.error_code === "ORDER_STATUS_INDETERMINATE") && !r.order;
          return (
            <div key={m.id} className="mr-4 space-y-2">
              <div className="whitespace-pre-wrap rounded-2xl rounded-bl-sm bg-stone-100 p-3 text-sm"><span className="sr-only">Genie said: </span>{r.message}</div>
              {r.warnings.map((w) => <Notice key={w} tone="warn">{w}</Notice>)}
              {r.recommendations.length > 0 && (() => {
                const list = (
                  <ul className="space-y-2" aria-label="Recommendations">
                    {r.recommendations.map((o) => <RecommendationCard key={o.dish_id} o={o} enabled={lastRecs?.id === m.id && !busy} onSend={send} />)}
                  </ul>
                );
                // When Genie already picked one and previewed it, the other matches stay available but out of the way.
                return r.order_preview ? <details><summary className="cursor-pointer text-xs font-medium text-stone-700">Other matches ({r.recommendations.length})</summary><div className="mt-2">{list}</div></details> : list;
              })()}
              {!r.order_preview && r.cart && !r.order && r.recommendations.length === 0 && <CartSummary cart={r.cart} />}
              {r.order_preview && <OrderPreviewCard p={r.order_preview} pending={r.pending_confirmation} active={isLatest && r.pending_confirmation !== null} busy={busy} onSend={send}
                inactiveNote={waitingPreview?.id === m.id && !isLatest ? "Still waiting for your answer. See the latest message below." : undefined} />}
              {isLatest && !r.order_preview && r.pending_confirmation?.stage === "first" && waitingPreview?.response.order_preview && (
                <OrderPreviewCard p={waitingPreview.response.order_preview} pending={r.pending_confirmation} active busy={busy} onSend={send} />
              )}
              {isLatest && r.pending_confirmation?.stage === "second" && <SecondConfirmation pending={r.pending_confirmation} busy={busy} onSend={send} />}
              {r.order && <PlacedOrderCard o={r.order} onOpenOrders={onOpenOrders} />}
              {unknown && <UnknownOutcome onOpenOrders={onOpenOrders} />}
              {isLatest && !busy && r.next_actions.filter((a) => !IS_CONSENT(a)).length > 0 && (
                <div className="flex flex-wrap gap-1.5" aria-label="Suggested replies">
                  {r.next_actions.filter((a) => !IS_CONSENT(a)).map((a) => <Button key={a} variant="secondary" className="!px-2 !py-1 text-xs" onClick={() => send(a)}>{a}</Button>)}
                </div>
              )}
              <ToolTrace calls={r.tool_calls} />
            </div>
          );
        })}
        {busy && <p className="flex items-center gap-2 text-sm text-stone-700" role="status" aria-live="polite"><span className="h-2 w-2 animate-pulse rounded-full bg-brand-700" aria-hidden="true" />{status || "Thinking..."}</p>}
        <div ref={endRef} />
      </div>
      <div className="border-t border-stone-200 p-3">
        <div className="mb-2 flex min-w-0 gap-1.5 overflow-x-auto pb-1" aria-label="Quick prompts">
          {QUICK_PROMPTS.map((q) => <button key={q} type="button" disabled={busy} onClick={() => send(q)} className="shrink-0 rounded-full border border-stone-300 bg-white px-3 py-1 text-xs hover:bg-stone-100 disabled:text-stone-400">{q}</button>)}
        </div>
        <form onSubmit={(e) => { e.preventDefault(); const t = draft; setDraft(""); void send(t); }} className="flex items-end gap-2">
          <label htmlFor="genie-input" className="sr-only">Message Genie</label>
          <textarea id="genie-input" value={draft} rows={1} maxLength={1000} placeholder="What would you like to eat?" disabled={busy}
            onChange={(e) => setDraft(e.target.value)}
            onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); if (draft.trim() && !busy) { const t = draft; setDraft(""); void send(t); } } }}
            className="max-h-32 min-h-10 flex-1 resize-none rounded-lg border border-stone-400 px-3 py-2 text-sm disabled:bg-stone-100" />
          <Button type="submit" disabled={busy || !draft.trim()} aria-label="Send message"><Send className="h-4 w-4" aria-hidden="true" /></Button>
        </form>
      </div>
    </section>
  );
}
