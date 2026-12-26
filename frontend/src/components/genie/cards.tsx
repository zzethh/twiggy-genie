import { useQuery } from "@tanstack/react-query";
import { ChevronDown, ShieldCheck } from "lucide-react";
import { listOrders } from "../../api/endpoints";
import { AllergenInfo, Button, Notice, Rating, Spice, VegMark } from "../common/ui";
import { TOOL_LABEL, formatPrice, formatRupees, isFinalStatus, statusLabel } from "../../utils/format";
import type { AgentCart, AgentOrder, AgentPreview, AgentResponse, Option, PendingConfirmation } from "../../types";

export function RecommendationCard({ o, enabled, onSend }: { o: Option; enabled: boolean; onSend: (text: string) => void }) {
  return (
    <li className="rounded-xl border border-stone-200 bg-white p-3">
      <div className="flex items-start justify-between gap-2">
        <h4 className="text-sm font-semibold"><span className="mr-1.5 inline-flex h-5 w-5 items-center justify-center rounded-full bg-brand-100 text-xs text-brand-800">{o.n}</span>{o.dish_name}</h4>
        <span className="shrink-0 text-sm font-semibold">{formatPrice(o.price_paise)}</span>
      </div>
      <p className="mt-0.5 text-xs text-stone-700">{o.restaurant_name} <span aria-hidden="true">·</span> <Rating value={o.restaurant_rating} /></p>
      <div className="mt-1.5 flex flex-wrap items-center gap-x-3 gap-y-1">
        <VegMark type={o.veg_type as never} />
        <Spice level={o.spice_level} />
      </div>
      <p className="mt-1"><AllergenInfo allergens={o.allergens} /></p>
      <p className="mt-1 text-xs text-stone-600">Why: {o.reason}</p>
      {o.warnings.map((w) => <p key={w} className="mt-1 text-xs font-medium text-amber-900">{w}</p>)}
      {enabled && (
        <div className="mt-2 flex gap-2">
          <Button onClick={() => onSend(`add option ${o.n}`)} aria-label={`Add option ${o.n}, ${o.dish_name}, to cart`}>Add to cart</Button>
          <Button variant="secondary" onClick={() => onSend(`what about option ${o.n}`)} aria-label={`Details of option ${o.n}`}>Details</Button>
        </div>
      )}
    </li>
  );
}

function Lines({ items }: { items: { name: string; quantity: number; line_total: number }[] }) {
  return <ul className="space-y-0.5 text-sm">{items.map((i) => <li key={i.name} className="flex justify-between gap-2"><span>{i.quantity} × {i.name}</span><span>{formatRupees(i.line_total)}</span></li>)}</ul>;
}

export function CartSummary({ cart }: { cart: AgentCart }) {
  if (cart.is_empty) return <p className="text-sm text-stone-700">Cart is empty.</p>;
  return (
    <div className="rounded-xl border border-stone-200 bg-white p-3">
      <p className="mb-1 text-xs font-semibold uppercase tracking-wide text-stone-600">Cart · {cart.restaurant?.name}</p>
      <Lines items={cart.items} />
      <p className="mt-1 flex justify-between border-t border-stone-200 pt-1 text-sm font-semibold"><span>Total</span><span>{formatRupees(cart.total)}</span></p>
    </div>
  );
}

/** What the backend quoted. Whether and how to ask for confirmation comes from `pending` (server state), not from wording. */
export function OrderPreviewCard({ p, pending, active, busy, onSend, inactiveNote = "This preview is no longer current." }: {
  p: AgentPreview; pending: PendingConfirmation | null; active: boolean; busy: boolean; onSend: (t: string) => void; inactiveNote?: string;
}) {
  return (
    <section aria-label="Order preview" className="rounded-xl border-2 border-brand-700 bg-brand-50 p-3">
      <h4 className="text-sm font-bold text-brand-800">Review your order</h4>
      <p className="text-xs text-stone-700">{p.restaurant.name} · delivering to {p.delivery_address} in about {p.eta_minutes} min</p>
      <div className="my-2"><Lines items={p.items} /></div>
      {p.delivery_fee > 0 && <p className="flex justify-between text-sm"><span>Delivery</span><span>{formatRupees(p.delivery_fee)}</span></p>}
      <p className="flex justify-between border-t border-brand-200 pt-1 text-base font-bold"><span>Total</span><span>{formatRupees(p.total)}</span></p>
      {p.requires_reconfirmation && (
        <p className="mt-1 text-xs text-stone-800">You'll be asked to confirm a second time because this order {p.reconfirm_reasons.includes("HIGH_VALUE") ? "is above ₹2,000" : ""}{p.reconfirm_reasons.length > 1 ? " and " : ""}{p.reconfirm_reasons.includes("OVER_BUDGET") ? "is over your budget" : ""}.</p>
      )}
      {active && pending?.stage === "first" && <ConfirmButtons busy={busy} onSend={onSend} yes="Yes, place this order" no="No, don't place it" />}
      {!active && <p className="mt-2 text-xs text-stone-600">{inactiveNote}</p>}
    </section>
  );
}

export function SecondConfirmation({ pending, busy, onSend }: { pending: PendingConfirmation; busy: boolean; onSend: (t: string) => void }) {
  return (
    <section aria-label="Second confirmation" className="rounded-xl border-2 border-red-800 bg-red-50 p-3">
      <h4 className="text-sm font-bold text-red-900">Please confirm once more</h4>
      <p className="text-sm">Nothing has been placed yet. To place this order for exactly <strong>{formatRupees(pending.total)}</strong>, confirm again.</p>
      <ConfirmButtons busy={busy} onSend={onSend} yes={`Yes, place it for ${formatRupees(pending.total)}`} no="No, leave it" />
    </section>
  );
}

function ConfirmButtons({ busy, onSend, yes, no }: { busy: boolean; onSend: (t: string) => void; yes: string; no: string }) {
  return (
    <div className="mt-2 flex flex-wrap gap-2">
      <Button disabled={busy} onClick={() => onSend("yes")}>{yes}</Button>
      <Button variant="secondary" disabled={busy} onClick={() => onSend("no")}>{no}</Button>
    </div>
  );
}

export function PlacedOrderCard({ o, onOpenOrders }: { o: AgentOrder; onOpenOrders: () => void }) {
  // The backend's order list is the single source of truth for status. This is read-only: it never places, changes or retries anything.
  const orders = useQuery({
    queryKey: ["orders"], queryFn: listOrders, staleTime: 0,
    refetchInterval: (q) => {
      if (q.state.status === "error") return false; // stop polling on failure; focus or the Orders page refetches
      const mine = q.state.data?.items.find((x) => x.id === o.order_id);
      return mine && isFinalStatus(mine.status) ? false : 5000;
    },
  });
  const live = orders.data?.items.find((x) => x.id === o.order_id);
  const status = live?.status ?? o.status;
  const stale = orders.isError;
  return (
    <section aria-label="Order placed" className="rounded-xl border-2 border-green-800 bg-green-50 p-3">
      <h4 className="flex items-center gap-1.5 text-sm font-bold text-green-900"><ShieldCheck className="h-4 w-4" aria-hidden="true" />Order {o.order_id} placed</h4>
      <p className="text-xs text-stone-700" data-testid={`card-status-${o.order_id}`}>
        {o.restaurant.name} · {statusLabel(status)}{isFinalStatus(status) ? "" : ` · about ${o.eta_minutes} min`}
        {stale && <span className="text-stone-600"> (couldn't refresh, may be out of date)</span>}
      </p>
      <div className="my-2"><Lines items={o.items} /></div>
      <p className="flex justify-between border-t border-green-200 pt-1 text-sm font-bold"><span>Total</span><span>{formatRupees(o.total)}</span></p>
      <Button className="mt-2" variant="secondary" onClick={onOpenOrders}>Track this order</Button>
    </section>
  );
}

export function UnknownOutcome({ onOpenOrders }: { onOpenOrders: () => void }) {
  return (
    <Notice tone="warn" action={<Button variant="secondary" onClick={onOpenOrders}>Check my orders</Button>}>
      The result of placing this order couldn't be confirmed. It has not been retried. Check your orders before trying again.
    </Notice>
  );
}

export function ToolTrace({ calls }: { calls: AgentResponse["tool_calls"] }) {
  if (calls.length === 0) return null;
  return (
    <details className="text-xs text-stone-700">
      <summary className="inline-flex cursor-pointer items-center gap-1 font-medium"><ChevronDown className="h-3.5 w-3.5" aria-hidden="true" />What I checked ({calls.length})</summary>
      <ul className="mt-1 space-y-0.5">
        {calls.map((c, i) => (
          <li key={i}>{TOOL_LABEL[c.tool] ?? c.tool}: {c.ok ? "done" : `did not succeed (${c.error_code ?? "error"})`} <span className="text-stone-500">({c.ms} ms)</span></li>
        ))}
      </ul>
    </details>
  );
}
