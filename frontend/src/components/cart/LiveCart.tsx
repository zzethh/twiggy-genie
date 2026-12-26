import { ShoppingBag } from "lucide-react";
import { useQuery } from "@tanstack/react-query";
import { getCart } from "../../api/endpoints";
import { formatPrice } from "../../utils/format";

/** A compact cart that sits beside the conversation and refreshes after every turn (the chat invalidates the "cart" query). */
export function LiveCart() {
  const cart = useQuery({ queryKey: ["cart"], queryFn: getCart, staleTime: 0 });
  const c = cart.data;
  const count = c?.items.reduce((n, i) => n + i.quantity, 0) ?? 0;
  return (
    <details open={count > 0} data-testid="live-cart" className="border-b border-stone-200 bg-stone-50 px-4 py-2 text-sm">
      <summary className="flex cursor-pointer items-center gap-2 font-medium">
        <ShoppingBag className="h-4 w-4 text-brand-700" aria-hidden="true" />
        <span>Live cart</span>
        <span className="text-stone-600">{count === 0 ? "empty" : `${count} item${count > 1 ? "s" : ""} · ${formatPrice(c!.total_paise)}`}</span>
      </summary>
      {c && c.items.length > 0 && (
        <ul className="mt-2 space-y-1" aria-label="Items in your cart">
          {c.items.map((i) => (
            <li key={i.dish_id} className="flex justify-between gap-2">
              <span className="min-w-0 truncate">{i.quantity} × {i.name}{!i.safe_for_user || !i.is_available ? " (check)" : ""}</span>
              <span className="shrink-0 tabular-nums">{formatPrice(i.line_total_paise)}</span>
            </li>
          ))}
          {c.restaurant && <li className="text-xs text-stone-600">from {c.restaurant.name}{c.eta_minutes ? ` · about ${c.eta_minutes} min` : ""}</li>}
        </ul>
      )}
    </details>
  );
}
