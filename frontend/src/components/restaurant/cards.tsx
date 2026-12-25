import { Clock, MapPin, Plus } from "lucide-react";
import { Button, AllergenInfo, CuisineArt, Rating, Spice, VegMark } from "../common/ui";
import { formatPrice } from "../../utils/format";
import type { Dish, Restaurant } from "../../types";

export function RestaurantCard({ r, onOpen }: { r: Restaurant; onOpen: (id: string) => void }) {
  return (
    <article className="flex flex-col gap-3 rounded-2xl border border-stone-200 bg-white p-3 shadow-sm">
      <CuisineArt cuisine={r.cuisine} />
      <div className="flex items-start justify-between gap-2">
        <div className="min-w-0">
          <h3 className="truncate text-base font-semibold">{r.name}</h3>
          <p className="text-sm text-stone-700">{r.cuisine} · {"₹".repeat(r.price_band)}<span className="sr-only"> price band {r.price_band} of 4</span></p>
        </div>
        <Rating value={r.rating} />
      </div>
      <ul className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-stone-700">
        <li className="inline-flex items-center gap-1"><MapPin className="h-3.5 w-3.5" aria-hidden="true" />{r.distance_km} km away</li>
        {r.eta_minutes !== null && <li className="inline-flex items-center gap-1"><Clock className="h-3.5 w-3.5" aria-hidden="true" />about {r.eta_minutes} min</li>}
        <li className={r.is_open ? "font-medium text-green-800" : "font-medium text-red-800"}>{r.is_open ? "Open now" : "Closed, can't take orders"}</li>
        {r.matching_dishes !== null && <li>{r.matching_dishes} dishes fit you</li>}
      </ul>
      <Button variant="secondary" onClick={() => onOpen(r.id)} aria-label={`View menu of ${r.name}`}>View menu</Button>
    </article>
  );
}

export function DishCard({ d, cuisine, myAllergens, canOrder, pending, onAdd }: {
  d: Dish; cuisine: string; myAllergens: string[]; canOrder: boolean; pending: boolean; onAdd: (id: string) => void;
}) {
  const blocked = !d.safe_for_user;
  const orderable = d.is_available && !blocked && canOrder;
  return (
    <article className={`flex gap-3 rounded-2xl border bg-white p-3 shadow-sm ${blocked ? "border-red-200" : "border-stone-200"}`}>
      <div className="hidden w-20 shrink-0 sm:block"><CuisineArt cuisine={cuisine} className="h-full min-h-20" /></div>
      <div className="flex min-w-0 flex-1 flex-col gap-1.5">
        <div className="flex items-start justify-between gap-2">
          <h3 className="text-sm font-semibold sm:text-base">{d.name}</h3>
          <span className="shrink-0 text-sm font-semibold">{formatPrice(d.price_paise)}</span>
        </div>
        <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
          <VegMark type={d.veg_type} jain={d.jain_friendly} />
          <Spice level={d.spice_level} />
          <Rating value={d.rating} />
        </div>
        <AllergenInfo allergens={d.allergens} mine={myAllergens} />
        {blocked && <p className="text-xs font-medium text-red-900">Not suitable for you: {d.violations.map((v) => v.detail).join(" ")}</p>}
        {!d.is_available && <p className="text-xs font-medium text-stone-700">Currently unavailable</p>}
        <div className="mt-1 flex items-center justify-between gap-2">
          <span className="text-xs text-stone-600">Ready in about {d.eta_minutes} min</span>
          <Button disabled={!orderable || pending} onClick={() => onAdd(d.id)} aria-label={`Add ${d.name} to cart`}>
            <Plus className="h-4 w-4" aria-hidden="true" />Add
          </Button>
        </div>
      </div>
    </article>
  );
}
