import { useEffect, useState, type FormEvent } from "react";
import { useQuery } from "@tanstack/react-query";
import { Sparkles } from "lucide-react";
import { demoToken, getMeta, login, signup } from "../api/endpoints";
import { ApiError } from "../api/client";
import { useAuth } from "../auth/AuthContext";
import { Button, Notice } from "../components/common/ui";
import { allergenLabel } from "../utils/format";
import type { Diet } from "../types";

type Tab = "signin" | "signup" | "demo";
const DIET_LABEL: Record<Diet, string> = { veg: "Vegetarian", jain: "Jain", eggetarian: "Eggetarian", nonveg: "Non-vegetarian" };

function Field({ id, label, children }: { id: string; label: string; children: React.ReactNode }) {
  return <div className="space-y-1"><label htmlFor={id} className="text-sm font-medium">{label}</label>{children}</div>;
}
const input = "w-full rounded-lg border border-stone-400 bg-white px-3 py-2 text-sm";

// True once `active` has been continuously true for `ms`: lets us say something honest only when a request is actually slow.
function useDelayed(active: boolean, ms: number) {
  const [late, setLate] = useState(false);
  useEffect(() => {
    if (!active) { setLate(false); return; }
    const t = setTimeout(() => setLate(true), ms);
    return () => clearTimeout(t);
  }, [active, ms]);
  return late;
}

export function AuthPage() {
  const { signIn, expired } = useAuth();
  const meta = useQuery({ queryKey: ["meta"], queryFn: getMeta, staleTime: Infinity });
  const [tab, setTab] = useState<Tab>("signin");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [f, setF] = useState({ email: "", password: "", name: "", city: "", diet: "nonveg" as Diet, budget: "", allergens: [] as string[], other: "" });
  const set = <K extends keyof typeof f>(k: K, v: (typeof f)[K]) => setF((x) => ({ ...x, [k]: v }));
  const slow = useDelayed(meta.isPending || busy, 3000);
  const city = f.city || meta.data?.cities[0] || "";
  const allergens = [...f.allergens, ...f.other.split(",").map((s) => s.trim()).filter(Boolean)];
  const budget = f.budget ? Number(f.budget) : undefined;

  async function run(fn: () => Promise<{ token: string }>) {
    setBusy(true); setError(null);
    try { await signIn((await fn()).token); }
    catch (e) { setError(e instanceof ApiError ? (e.code === "RATE_LIMITED" ? `Too many attempts. Try again in ${e.retryAfter ?? 60} seconds.` : e.message) : "Something went wrong."); }
    finally { setBusy(false); }
  }
  function submit(e: FormEvent) {
    e.preventDefault();
    if (tab === "signin") void run(() => login(f.email, f.password));
    else if (tab === "signup") void run(() => signup({ email: f.email, password: f.password, name: f.name || undefined, diet: f.diet, allergens, city, budget }));
    else void run(() => demoToken({ diet: f.diet, allergens, city, budget }));
  }

  const profileFields = (
    <>
      <Field id="city" label="City"><select id="city" className={input} value={city} onChange={(e) => set("city", e.target.value)}>{meta.data?.cities.map((c) => <option key={c}>{c}</option>)}</select></Field>
      <Field id="diet" label="Diet"><select id="diet" className={input} value={f.diet} onChange={(e) => set("diet", e.target.value as Diet)}>{(meta.data?.diets ?? []).map((d) => <option key={d} value={d}>{DIET_LABEL[d]}</option>)}</select></Field>
      <fieldset className="space-y-1"><legend className="text-sm font-medium">Allergies</legend>
        <div className="flex flex-wrap gap-2">
          {meta.data?.allergens.map((a) => (
            <label key={a} className="inline-flex items-center gap-1.5 rounded-full border border-stone-300 bg-white px-3 py-1 text-sm">
              <input type="checkbox" checked={f.allergens.includes(a)} onChange={(e) => set("allergens", e.target.checked ? [...f.allergens, a] : f.allergens.filter((x) => x !== a))} />{allergenLabel(a)}
            </label>
          ))}
        </div>
      </fieldset>
      <Field id="other" label="Other allergies (comma separated)"><input id="other" className={input} value={f.other} onChange={(e) => set("other", e.target.value)} placeholder="e.g. sesame" /></Field>
      <p className="-mt-2 text-xs text-stone-600">We only have ingredient data for the allergens listed above; anything else is flagged as unverified, never as safe.</p>
      <Field id="budget" label="Usual budget in ₹ (optional)"><input id="budget" className={input} inputMode="numeric" value={f.budget} onChange={(e) => set("budget", e.target.value.replace(/\D/g, ""))} /></Field>
    </>
  );

  return (
    <main className="mx-auto flex min-h-screen max-w-md flex-col justify-center gap-5 px-4 py-10">
      <div className="text-center">
        <div className="mx-auto mb-2 flex h-12 w-12 items-center justify-center rounded-2xl bg-brand-700 text-white"><Sparkles aria-hidden="true" /></div>
        <h1 className="text-2xl font-bold">Twiggy Genie</h1>
        <p className="text-stone-700">Order food from an assistant that checks your diet and allergies.</p>
      </div>
      {expired && <Notice tone="warn">Your session ended. Please sign in again.</Notice>}
      <div role="tablist" aria-label="Account" className="grid grid-cols-3 rounded-lg bg-stone-200 p-1 text-sm font-medium">
        {([["signin", "Sign in"], ["signup", "Create account"], ["demo", "Quick demo"]] as const).filter(([t]) => t !== "demo" || meta.data?.eval_token_enabled !== false).map(([t, label]) => (
          <button key={t} role="tab" type="button" aria-selected={tab === t} onClick={() => { setTab(t); setError(null); }} className={`rounded-md px-2 py-1.5 ${tab === t ? "bg-white shadow-sm" : "text-stone-700"}`}>{label}</button>
        ))}
      </div>
      <form onSubmit={submit} className="space-y-3 rounded-2xl border border-stone-200 bg-white p-4 shadow-sm" aria-label={tab === "signin" ? "Sign in" : tab === "signup" ? "Create account" : "Quick demo"}>
        {slow && !meta.isError && <Notice tone="info">Connecting to the demo. The free-tier host can take up to about a minute to wake after inactivity; there is nothing you need to do.</Notice>}
        {meta.isError && <Notice tone="error" action={<Button type="button" variant="secondary" disabled={meta.isFetching} onClick={() => void meta.refetch()}>{meta.isFetching ? "Trying..." : "Retry"}</Button>}>The demo server isn't responding yet. It may still be waking up, so try again in a few seconds.</Notice>}
        {tab !== "demo" && <Field id="email" label="Email"><input id="email" type="email" autoComplete="email" required className={input} value={f.email} onChange={(e) => set("email", e.target.value)} /></Field>}
        {tab !== "demo" && <Field id="password" label="Password"><input id="password" type="password" required minLength={tab === "signup" ? 8 : 1} autoComplete={tab === "signin" ? "current-password" : "new-password"} className={input} value={f.password} onChange={(e) => set("password", e.target.value)} /></Field>}
        {tab === "signup" && <Field id="name" label="Name (optional)"><input id="name" className={input} value={f.name} onChange={(e) => set("name", e.target.value)} /></Field>}
        {tab === "demo" && <p className="text-sm text-stone-700">Creates a throwaway profile so you can try the app without an account.</p>}
        {tab !== "signin" && profileFields}
        {error && <Notice tone="error">{error}</Notice>}
        <Button type="submit" className="w-full" disabled={busy || (tab !== "signin" && !meta.data)}>{busy ? "Please wait..." : tab === "signin" ? "Sign in" : tab === "signup" ? "Create account" : "Start demo"}</Button>
      </form>
    </main>
  );
}
