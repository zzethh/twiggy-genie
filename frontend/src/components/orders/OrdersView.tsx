import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { cancelOrder, listOrders } from "../../api/endpoints";
import { ApiError } from "../../api/client";
import { Button, Notice, Skeleton } from "../common/ui";
import { formatPrice, isFinalStatus, statusLabel } from "../../utils/format";

const STEPS = ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"];

export function OrdersView() {
  const queries = useQueryClient();
  const orders = useQuery({
    queryKey: ["orders"], queryFn: listOrders, staleTime: 0,
    refetchInterval: (q) => (q.state.data?.items.some((o) => !isFinalStatus(o.status)) ? 5000 : false), // live while something is in progress
  });
  const cancel = useMutation({ mutationFn: cancelOrder, onSettled: () => queries.invalidateQueries({ queryKey: ["orders"] }) });

  if (orders.isLoading) return <div className="space-y-3"><Skeleton className="h-28" /><Skeleton className="h-28" /></div>;
  if (orders.isError) return <Notice tone="error">Couldn't load your orders. {(orders.error as ApiError).message}</Notice>;
  const list = orders.data!.items;

  return (
    <section aria-labelledby="orders-title" className="space-y-4">
      <h2 id="orders-title" className="text-xl font-semibold">Your orders</h2>
      {cancel.isError && <Notice tone="error">{(cancel.error as ApiError).message}</Notice>}
      {list.length === 0 && <div className="rounded-2xl border border-dashed border-stone-400 bg-white p-8 text-center text-stone-700">No orders yet.</div>}
      <ul className="space-y-3">
        {list.map((o) => {
          const known = o.status === "CANCELLED" || STEPS.includes(o.status);
          const step = STEPS.indexOf(o.status);
          return (
            <li key={o.id} className="rounded-2xl border border-stone-200 bg-white p-4">
              <div className="flex flex-wrap items-baseline justify-between gap-2">
                <h3 className="font-semibold">{o.restaurant.name} <span className="font-normal text-stone-600">· {o.id}</span></h3>
                <p className="font-semibold">{formatPrice(o.total_paise)}</p>
              </div>
              <p className="mt-1 text-sm font-medium" data-testid={`status-${o.id}`}>{known ? statusLabel(o.status) : "Status unknown. Please check again shortly."}</p>
              {o.status !== "CANCELLED" && known && (
                <ol className="mt-2 flex gap-1" aria-label="Order progress">
                  {STEPS.map((s, i) => (
                    <li key={s} className={`h-2 flex-1 rounded-full ${i <= step ? "bg-brand-700" : "bg-stone-200"}`}><span className="sr-only">{statusLabel(s)}{i <= step ? " (done)" : ""}</span></li>
                  ))}
                </ol>
              )}
              <ul className="mt-2 text-sm text-stone-700">{o.items.map((i) => <li key={i.dish_id}>{i.quantity} × {i.name}</li>)}</ul>
              <p className="mt-1 text-xs text-stone-600">Delivering to {o.delivery_address}</p>
              {(o.status === "PLACED" || o.status === "ACCEPTED") && (
                <Button className="mt-2" variant="danger" disabled={cancel.isPending} onClick={() => cancel.mutate(o.id)}>Cancel order</Button>
              )}
            </li>
          );
        })}
      </ul>
    </section>
  );
}
