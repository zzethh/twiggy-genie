import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft } from "lucide-react";
import { addToCart, clearCart, getMenu } from "../api/endpoints";
import { ApiError } from "../api/client";
import { DishCard } from "../components/restaurant/cards";
import { Button, Notice, Rating, Skeleton } from "../components/common/ui";
import type { Profile } from "../types";

export function RestaurantPage({ id, profile, onBack, onOpenCart }: { id: string; profile: Profile; onBack: () => void; onOpenCart: () => void }) {
  const queries = useQueryClient();
  const menu = useQuery({ queryKey: ["menu", id], queryFn: () => getMenu(id), staleTime: 30_000 });
  const add = useMutation({
    mutationFn: (dishId: string) => addToCart(dishId, 1),
    onSuccess: (cart) => queries.setQueryData(["cart"], cart),
  });
  const clear = useMutation({ mutationFn: clearCart, onSuccess: (cart) => { queries.setQueryData(["cart"], cart); add.reset(); } });
  const err = add.error as ApiError | null;

  return (
    <section aria-labelledby="menu-title" className="space-y-4">
      <Button variant="ghost" onClick={onBack}><ArrowLeft className="h-4 w-4" aria-hidden="true" />All restaurants</Button>
      {menu.isLoading && <div className="space-y-3"><Skeleton className="h-16" /><Skeleton className="h-28" /><Skeleton className="h-28" /></div>}
      {menu.isError && <Notice tone="error">Couldn't load this menu. {(menu.error as ApiError).message}</Notice>}
      {menu.data && (() => {
        const { restaurant: r, dishes } = menu.data;
        const unsafe = dishes.filter((d) => !d.safe_for_user).length;
        return (
          <>
            <header className="flex flex-wrap items-center justify-between gap-2">
              <div><h2 id="menu-title" className="text-xl font-semibold">{r.name}</h2><p className="text-sm text-stone-700">{r.cuisine} · {r.distance_km} km · {r.open_hours}</p></div>
              <Rating value={r.rating} />
            </header>
            {!r.is_open && <Notice tone="warn">This restaurant is closed, so it can't take orders right now.</Notice>}
            {unsafe > 0 && <Notice tone="info">{unsafe} dishes are marked "Not suitable" because of your diet or allergies. They can't be added.</Notice>}
            {profile.unverified_allergens.length > 0 && <Notice tone="warn">We have no ingredient data for {profile.unverified_allergens.join(", ")}, so dishes are not checked against it. Please ask the restaurant.</Notice>}
            {add.isSuccess && <Notice tone="info" action={<Button variant="secondary" onClick={onOpenCart}>View cart</Button>}>Added to your cart.</Notice>}
            {err && (
              <Notice tone="error" action={err.code === "CART_RESTAURANT_MISMATCH" ? <Button variant="secondary" disabled={clear.isPending} onClick={() => clear.mutate()}>Clear cart</Button> : undefined}>
                {err.code === "CART_RESTAURANT_MISMATCH" ? "Your cart has items from another restaurant. Clear it to order from here." : err.message}
              </Notice>
            )}
            <div className="grid gap-3 lg:grid-cols-2">
              {dishes.map((d) => <DishCard key={d.id} d={d} cuisine={r.cuisine} myAllergens={profile.allergens} canOrder={r.is_open} pending={add.isPending} onAdd={(dishId) => add.mutate(dishId)} />)}
            </div>
          </>
        );
      })()}
    </section>
  );
}
