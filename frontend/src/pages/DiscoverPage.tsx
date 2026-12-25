import { useEffect, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Search } from "lucide-react";
import { getMeta, searchRestaurants, type RestaurantFilters } from "../api/endpoints";
import { RestaurantCard } from "../components/restaurant/cards";
import { Notice, Skeleton } from "../components/common/ui";
import type { ApiError } from "../api/client";

function useDebounced<T>(value: T, ms = 300): T {
  const [v, setV] = useState(value);
  useEffect(() => { const t = setTimeout(() => setV(value), ms); return () => clearTimeout(t); }, [value, ms]);
  return v;
}
const select = "rounded-lg border border-stone-400 bg-white px-2 py-2 text-sm";

export function DiscoverPage({ city, onOpen }: { city: string; onOpen: (id: string) => void }) {
  const meta = useQuery({ queryKey: ["meta"], queryFn: getMeta, staleTime: Infinity });
  const [q, setQ] = useState("");
  const [cuisine, setCuisine] = useState("");
  const [vegOnly, setVegOnly] = useState(false);
  const [minRating, setMinRating] = useState("");
  const [maxPrice, setMaxPrice] = useState("");
  const [maxEta, setMaxEta] = useState("");
  const [showClosed, setShowClosed] = useState(false);
  const dq = useDebounced(q);
  const filters: RestaurantFilters = {
    dish: dq.trim() || undefined, cuisine: cuisine || undefined, veg_only: vegOnly, min_rating: minRating ? Number(minRating) : undefined,
    max_price: maxPrice ? Number(maxPrice) : undefined, max_eta: maxEta ? Number(maxEta) : undefined, open_only: !showClosed,
  };
  const results = useQuery({ queryKey: ["restaurants", city, filters], queryFn: () => searchRestaurants(filters), staleTime: 30_000 });

  return (
    <section aria-labelledby="discover-title" className="space-y-4">
      <h2 id="discover-title" className="text-xl font-semibold">Restaurants in {city}</h2>
      <form role="search" aria-label="Filter restaurants" onSubmit={(e) => e.preventDefault()} className="space-y-3 rounded-2xl border border-stone-200 bg-white p-3">
        <div className="relative">
          <label htmlFor="dish-search" className="sr-only">Search for a dish</label>
          <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-stone-500" aria-hidden="true" />
          <input id="dish-search" type="search" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search for a dish, e.g. biryani" className="w-full rounded-lg border border-stone-400 py-2 pl-9 pr-3 text-sm" />
        </div>
        <div className="flex flex-wrap items-center gap-2 text-sm">
          <label className="sr-only" htmlFor="f-cuisine">Cuisine</label>
          <select id="f-cuisine" className={select} value={cuisine} onChange={(e) => setCuisine(e.target.value)}><option value="">All cuisines</option>{meta.data?.cuisines.map((c) => <option key={c}>{c}</option>)}</select>
          <label className="sr-only" htmlFor="f-rating">Minimum rating</label>
          <select id="f-rating" className={select} value={minRating} onChange={(e) => setMinRating(e.target.value)}><option value="">Any rating</option><option value="3.5">3.5+ stars</option><option value="4">4+ stars</option><option value="4.5">4.5+ stars</option></select>
          <label className="sr-only" htmlFor="f-price">Maximum dish price</label>
          <select id="f-price" className={select} value={maxPrice} onChange={(e) => setMaxPrice(e.target.value)}><option value="">Any price</option><option value="150">Dishes up to ₹150</option><option value="250">Dishes up to ₹250</option><option value="350">Dishes up to ₹350</option></select>
          <label className="sr-only" htmlFor="f-eta">Maximum delivery time</label>
          <select id="f-eta" className={select} value={maxEta} onChange={(e) => setMaxEta(e.target.value)}><option value="">Any delivery time</option><option value="30">Within 30 min</option><option value="45">Within 45 min</option><option value="60">Within 60 min</option></select>
          <label className="inline-flex items-center gap-1.5"><input type="checkbox" checked={vegOnly} onChange={(e) => setVegOnly(e.target.checked)} />Vegetarian only</label>
          <label className="inline-flex items-center gap-1.5"><input type="checkbox" checked={showClosed} onChange={(e) => setShowClosed(e.target.checked)} />Show closed</label>
        </div>
        <p className="text-xs text-stone-600">Only restaurants with dishes that fit your diet and allergies are shown.</p>
      </form>
      {results.isLoading && <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3" aria-busy="true"><Skeleton className="h-64" /><Skeleton className="h-64" /><Skeleton className="h-64" /></div>}
      {results.isError && <Notice tone="error">Couldn't load restaurants. {(results.error as ApiError).message}</Notice>}
      {results.data && results.data.items.length === 0 && (
        <div className="rounded-2xl border border-dashed border-stone-400 bg-white p-8 text-center"><p className="font-medium">No restaurants match.</p><p className="text-sm text-stone-700">Try removing a filter, or ask Genie for alternatives.</p></div>
      )}
      {results.data && results.data.items.length > 0 && (
        <>
          <p className="text-sm text-stone-700" role="status">{results.data.total} restaurants</p>
          <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">{results.data.items.map((r) => <RestaurantCard key={r.id} r={r} onOpen={onOpen} />)}</div>
        </>
      )}
    </section>
  );
}
