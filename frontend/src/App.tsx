import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ClipboardList, LogOut, MapPin, ShoppingBag, Sparkles, Store } from "lucide-react";
import { getCart, getMeta, updateProfile } from "./api/endpoints";
import { useAuth } from "./auth/AuthContext";
import { CartView } from "./components/cart/CartView";
import { GenieChat } from "./components/genie/GenieChat";
import { OrdersView } from "./components/orders/OrdersView";
import { DiscoverPage } from "./pages/DiscoverPage";
import { AuthPage } from "./pages/AuthPage";
import { RestaurantPage } from "./pages/RestaurantPage";

type View = { name: "discover" } | { name: "restaurant"; id: string } | { name: "cart" } | { name: "orders" };
type Tab = "browse" | "genie";

export function App() {
  const { profile } = useAuth();
  return profile ? <Shell /> : <AuthPage />;
}

function Shell() {
  const { profile, signOut, refreshProfile } = useAuth();
  const queries = useQueryClient();
  const [view, setView] = useState<View>({ name: "discover" });
  const [tab, setTab] = useState<Tab>("browse"); // phones show one panel at a time; desktops show both
  const [injected, setInjected] = useState<{ id: number; text: string } | null>(null);
  const meta = useQuery({ queryKey: ["meta"], queryFn: getMeta, staleTime: Infinity });
  const cart = useQuery({ queryKey: ["cart"], queryFn: getCart, staleTime: 0 });
  const city = useMutation({
    mutationFn: (c: string) => updateProfile({ city: c }),
    onSuccess: async () => { await refreshProfile(); await queries.invalidateQueries(); setView({ name: "discover" }); },
  });
  const count = cart.data?.items.reduce((n, i) => n + i.quantity, 0) ?? 0;
  const go = (v: View) => { setView(v); setTab("browse"); };
  const ask = (text: string) => { setInjected({ id: Date.now(), text }); setTab("genie"); };

  const nav = [
    { label: "Browse", icon: Store, active: view.name === "discover" || view.name === "restaurant", onClick: () => go({ name: "discover" }) },
    { label: `Cart${count ? ` (${count})` : ""}`, icon: ShoppingBag, active: view.name === "cart", onClick: () => go({ name: "cart" }) },
    { label: "Orders", icon: ClipboardList, active: view.name === "orders", onClick: () => go({ name: "orders" }) },
  ];

  return (
    <div className="min-h-screen pb-16 lg:pb-0">
      <header className="sticky top-0 z-20 border-b border-stone-200 bg-white/95 backdrop-blur">
        <div className="mx-auto flex max-w-7xl items-center gap-3 px-4 py-2">
          <div className="flex items-center gap-2 font-bold"><span className="flex h-8 w-8 items-center justify-center rounded-lg bg-brand-700 text-white"><Sparkles className="h-4 w-4" aria-hidden="true" /></span><span className="hidden sm:inline">Twiggy Genie</span></div>
          <label className="ml-auto flex items-center gap-1 text-sm"><MapPin className="h-4 w-4 text-brand-700" aria-hidden="true" /><span className="sr-only">City</span>
            <select value={profile!.city} disabled={city.isPending} onChange={(e) => city.mutate(e.target.value)} className="rounded-md border border-stone-300 bg-white px-1.5 py-1 text-sm">
              {(meta.data?.cities ?? [profile!.city]).map((c) => <option key={c}>{c}</option>)}
            </select>
          </label>
          <nav aria-label="Main" className="hidden items-center gap-1 lg:flex">
            {nav.map((n) => <button key={n.label} type="button" onClick={n.onClick} aria-current={n.active ? "page" : undefined} className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-sm font-medium ${n.active ? "bg-brand-100 text-brand-800" : "text-stone-700 hover:bg-stone-100"}`}><n.icon className="h-4 w-4" aria-hidden="true" />{n.label}</button>)}
          </nav>
          <button type="button" onClick={signOut} className="inline-flex items-center gap-1 rounded-lg px-2 py-1.5 text-sm text-stone-700 hover:bg-stone-100" aria-label="Sign out"><LogOut className="h-4 w-4" aria-hidden="true" /><span className="hidden sm:inline">Sign out</span></button>
        </div>
      </header>

      <div className="mx-auto grid max-w-7xl grid-cols-[minmax(0,1fr)] gap-4 px-4 py-4 lg:grid-cols-[minmax(0,1fr)_420px]">
        <main className={`min-w-0 ${tab === "genie" ? "hidden lg:block" : ""}`} aria-label="Content">
          {view.name === "discover" && <DiscoverPage city={profile!.city} onOpen={(id) => go({ name: "restaurant", id })} />}
          {view.name === "restaurant" && <RestaurantPage id={view.id} profile={profile!} onBack={() => go({ name: "discover" })} onOpenCart={() => go({ name: "cart" })} />}
          {view.name === "cart" && <CartView onCheckout={() => ask("checkout")} />}
          {view.name === "orders" && <OrdersView />}
        </main>
        <aside className={`${tab === "genie" ? "block" : "hidden lg:block"} min-w-0 h-[calc(100vh-9.5rem)] lg:sticky lg:top-16 lg:h-[calc(100vh-5.5rem)]`}>
          <GenieChat injected={injected} onOpenOrders={() => go({ name: "orders" })} />
        </aside>
      </div>

      <nav aria-label="Sections" className="fixed inset-x-0 bottom-0 z-20 grid grid-cols-4 border-t border-stone-200 bg-white lg:hidden">
        {nav.map((n) => <button key={n.label} type="button" onClick={n.onClick} aria-current={tab === "browse" && n.active ? "page" : undefined} className={`flex flex-col items-center gap-0.5 py-2 text-xs font-medium ${tab === "browse" && n.active ? "text-brand-800" : "text-stone-700"}`}><n.icon className="h-5 w-5" aria-hidden="true" />{n.label}</button>)}
        <button type="button" onClick={() => setTab("genie")} aria-current={tab === "genie" ? "page" : undefined} className={`flex flex-col items-center gap-0.5 py-2 text-xs font-medium ${tab === "genie" ? "text-brand-800" : "text-stone-700"}`}><Sparkles className="h-5 w-5" aria-hidden="true" />Genie</button>
      </nav>
    </div>
  );
}
