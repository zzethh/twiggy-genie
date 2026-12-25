import { Minus, Plus, Trash2 } from "lucide-react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { clearCart, getCart, removeFromCart, setQuantity } from "../../api/endpoints";
import { ApiError } from "../../api/client";
import { Button, Notice, Skeleton } from "../common/ui";
import { formatPrice } from "../../utils/format";

export function CartView({ onCheckout }: { onCheckout: () => void }) {
  const queries = useQueryClient();
  const cart = useQuery({ queryKey: ["cart"], queryFn: getCart, staleTime: 0 });
  const change = useMutation({
    mutationFn: (a: { type: "qty"; id: string; q: number } | { type: "remove"; id: string } | { type: "clear" }) =>
      a.type === "qty" ? setQuantity(a.id, a.q) : a.type === "remove" ? removeFromCart(a.id) : clearCart(),
    onSuccess: (data) => queries.setQueryData(["cart"], data),
    onError: () => queries.invalidateQueries({ queryKey: ["cart"] }),
  });

  if (cart.isLoading) return <div className="space-y-3"><Skeleton className="h-20" /><Skeleton className="h-20" /></div>;
  if (cart.isError) return <Notice tone="error">Couldn't load your cart. {(cart.error as ApiError).message}</Notice>;
  const c = cart.data!;
  const busy = change.isPending;
  const problems = c.items.filter((i) => !i.is_available || !i.safe_for_user);

  return (
    <section aria-labelledby="cart-title" className="space-y-4">
      <h2 id="cart-title" className="text-xl font-semibold">Your cart</h2>
      {c.items.length === 0 ? (
        <div className="rounded-2xl border border-dashed border-stone-400 bg-white p-8 text-center text-stone-700">
          <p className="font-medium">Your cart is empty.</p>
          <p className="text-sm">Add a dish from a menu, or ask Genie what to eat.</p>
        </div>
      ) : (
        <>
          <p className="text-sm text-stone-700">From <strong>{c.restaurant?.name}</strong>{c.restaurant && !c.restaurant.is_open && " (closed right now)"}</p>
          {change.isError && <Notice tone="error">{(change.error as ApiError).message}</Notice>}
          {c.restaurant && !c.restaurant.is_open && <Notice tone="warn">This restaurant is closed, so it can't take your order.</Notice>}
          {problems.map((i) => (
            <Notice key={i.dish_id} tone="warn">{i.name}: {!i.is_available ? "no longer available." : i.violations.map((v) => v.detail).join(" ")} Remove it before ordering.</Notice>
          ))}
          <ul className="divide-y divide-stone-200 rounded-2xl border border-stone-200 bg-white">
            {c.items.map((i) => (
              <li key={i.dish_id} className="flex items-center gap-3 p-3">
                <div className="min-w-0 flex-1">
                  <p className="truncate font-medium">{i.name}</p>
                  <p className="text-sm text-stone-700">{formatPrice(i.unit_price_paise)} each</p>
                </div>
                <div className="flex items-center gap-1" role="group" aria-label={`Quantity of ${i.name}`}>
                  <Button variant="secondary" disabled={busy || i.quantity <= 1} aria-label={`Decrease quantity of ${i.name}`} onClick={() => change.mutate({ type: "qty", id: i.dish_id, q: i.quantity - 1 })}><Minus className="h-4 w-4" aria-hidden="true" /></Button>
                  <span className="w-8 text-center font-semibold" aria-live="polite">{i.quantity}</span>
                  <Button variant="secondary" disabled={busy || i.quantity >= 50} aria-label={`Increase quantity of ${i.name}`} onClick={() => change.mutate({ type: "qty", id: i.dish_id, q: i.quantity + 1 })}><Plus className="h-4 w-4" aria-hidden="true" /></Button>
                </div>
                <p className="w-20 text-right font-semibold">{formatPrice(i.line_total_paise)}</p>
                <Button variant="ghost" disabled={busy} aria-label={`Remove ${i.name}`} onClick={() => change.mutate({ type: "remove", id: i.dish_id })}><Trash2 className="h-4 w-4" aria-hidden="true" /></Button>
              </li>
            ))}
          </ul>
          <dl className="space-y-1 rounded-2xl border border-stone-200 bg-white p-4 text-sm">
            <div className="flex justify-between"><dt>Subtotal</dt><dd>{formatPrice(c.subtotal_paise)}</dd></div>
            {c.delivery_fee_paise > 0 && <div className="flex justify-between"><dt>Delivery</dt><dd>{formatPrice(c.delivery_fee_paise)}</dd></div>}
            <div className="flex justify-between text-base font-semibold"><dt>Total</dt><dd>{formatPrice(c.total_paise)}</dd></div>
            {c.eta_minutes !== null && <div className="flex justify-between text-stone-700"><dt>Estimated delivery</dt><dd>about {c.eta_minutes} min</dd></div>}
          </dl>
          <div className="flex flex-wrap gap-2">
            <Button disabled={busy || problems.length > 0 || !c.restaurant?.is_open} onClick={onCheckout}>Review order with Genie</Button>
            <Button variant="danger" disabled={busy} onClick={() => change.mutate({ type: "clear" })}>Clear cart</Button>
          </div>
          <p className="text-xs text-stone-600">Genie shows you the final order and only places it after you say yes.</p>
        </>
      )}
    </section>
  );
}
