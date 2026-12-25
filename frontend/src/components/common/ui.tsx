import { Cake, Fish, Flame, HeartPulse, Leaf, Salad, Soup, Utensils, UtensilsCrossed, Wheat, AlertTriangle, CircleAlert, type LucideIcon } from "lucide-react";
import type { ReactNode } from "react";
import { allergenLabel } from "../../utils/format";
import type { Dish } from "../../types";

const CUISINE_ART: Record<string, { icon: LucideIcon; bg: string }> = {
  "South Indian": { icon: Soup, bg: "from-amber-100 to-orange-200" },
  "North Indian": { icon: Utensils, bg: "from-orange-100 to-red-200" },
  Chinese: { icon: UtensilsCrossed, bg: "from-rose-100 to-orange-200" },
  "Street Food": { icon: Flame, bg: "from-yellow-100 to-amber-200" },
  Healthy: { icon: Salad, bg: "from-lime-100 to-emerald-200" },
  Seafood: { icon: Fish, bg: "from-sky-100 to-cyan-200" },
  Biryani: { icon: Wheat, bg: "from-amber-200 to-orange-300" },
  Desserts: { icon: Cake, bg: "from-pink-100 to-rose-200" },
};

/** Decorative category illustration. The dataset has no photos, so this never pretends to be one. */
export function CuisineArt({ cuisine, className = "h-24" }: { cuisine: string; className?: string }) {
  const art = CUISINE_ART[cuisine] ?? { icon: Utensils, bg: "from-stone-100 to-stone-200" };
  const Icon = art.icon;
  return (
    <div aria-hidden="true" className={`flex items-center justify-center rounded-xl bg-gradient-to-br ${art.bg} text-brand-800/70 ${className}`}>
      <Icon className="h-10 w-10" strokeWidth={1.5} />
    </div>
  );
}

export function VegMark({ type, jain }: { type: Dish["veg_type"]; jain?: boolean | null }) {
  const label = type === "veg" ? "Vegetarian" : type === "egg" ? "Contains egg" : type === "nonveg" ? "Non-vegetarian" : "Diet type unknown";
  const color = type === "veg" ? "border-green-700 text-green-700" : type === "egg" ? "border-amber-700 text-amber-700" : type === "nonveg" ? "border-red-700 text-red-700" : "border-stone-500 text-stone-500";
  return (
    <span className="inline-flex items-center gap-1.5 text-xs font-medium text-stone-700">
      <span aria-hidden="true" className={`inline-flex h-4 w-4 items-center justify-center border-2 ${color} ${type === "nonveg" ? "" : "rounded-sm"}`}>
        {type === "nonveg" ? <span className="h-0 w-0 border-x-4 border-b-[7px] border-x-transparent border-b-red-700" /> : <span className={`h-1.5 w-1.5 rounded-full bg-current`} />}
      </span>
      {label}
      {jain ? <span className="ml-1 rounded bg-green-50 px-1 text-green-800 ring-1 ring-green-200">Jain-friendly</span> : null}
    </span>
  );
}

export function Spice({ level }: { level: number }) {
  const words = ["Not spicy", "Very mild", "Mild", "Medium", "Hot", "Very hot"];
  return (
    <span className="inline-flex items-center gap-1 text-xs text-stone-700" title={`Spice level ${level} of 5`}>
      <span aria-hidden="true" className="flex">
        {Array.from({ length: 5 }, (_, i) => <Flame key={i} className={`h-3.5 w-3.5 ${i < level ? "text-brand-700" : "text-stone-300"}`} />)}
      </span>
      {words[level] ?? `Spice ${level}`}
    </span>
  );
}

/** Allergens as text. Unknown is shown as unknown, never as "none". */
export function AllergenInfo({ allergens, mine = [] }: { allergens: string[] | null; mine?: string[] }) {
  if (allergens === null) {
    return <span className="inline-flex items-center gap-1 text-xs text-amber-900"><CircleAlert className="h-3.5 w-3.5" aria-hidden="true" />Allergen data not available</span>;
  }
  if (allergens.length === 0) return <span className="text-xs text-stone-600">No listed allergens</span>;
  return (
    <span className="text-xs text-stone-700">Contains:{" "}
      {allergens.map((a, i) => (
        <span key={a} className={mine.includes(a) ? "font-semibold text-red-800 underline decoration-red-800" : ""}>
          {allergenLabel(a)}{mine.includes(a) ? " (yours)" : ""}{i < allergens.length - 1 ? ", " : ""}
        </span>
      ))}
    </span>
  );
}

export function Rating({ value }: { value: number }) {
  return <span className="inline-flex items-center gap-1 rounded bg-green-50 px-1.5 py-0.5 text-xs font-semibold text-green-900 ring-1 ring-green-200"><span aria-hidden="true">★</span>{value.toFixed(1)}<span className="sr-only"> out of 5</span></span>;
}

export function Skeleton({ className = "" }: { className?: string }) {
  return <div className={`skeleton rounded-xl ${className}`} aria-hidden="true" />;
}

export function Notice({ tone = "info", children, action }: { tone?: "info" | "warn" | "error"; children: ReactNode; action?: ReactNode }) {
  const styles = { info: "border-sky-300 bg-sky-50 text-sky-950", warn: "border-amber-400 bg-amber-50 text-amber-950", error: "border-red-400 bg-red-50 text-red-950" }[tone];
  const word = { info: "Note", warn: "Warning", error: "Problem" }[tone];
  return (
    <div role={tone === "error" ? "alert" : "status"} className={`flex items-start gap-2 rounded-lg border p-3 text-sm ${styles}`}>
      <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
      <div className="min-w-0 flex-1"><span className="font-semibold">{word}: </span>{children}</div>
      {action}
    </div>
  );
}

export function Button({ variant = "primary", className = "", ...props }: React.ButtonHTMLAttributes<HTMLButtonElement> & { variant?: "primary" | "secondary" | "danger" | "ghost" }) {
  const styles = {
    primary: "bg-brand-700 text-white hover:bg-brand-800 disabled:bg-stone-300 disabled:text-stone-600",
    secondary: "border border-stone-400 bg-white text-stone-900 hover:bg-stone-100 disabled:text-stone-400",
    danger: "border border-red-700 bg-white text-red-800 hover:bg-red-50 disabled:text-stone-400",
    ghost: "text-brand-800 hover:bg-brand-50 disabled:text-stone-400",
  }[variant];
  return <button type="button" className={`inline-flex items-center justify-center gap-1.5 rounded-lg px-3 py-2 text-sm font-semibold transition-colors disabled:cursor-not-allowed ${styles} ${className}`} {...props} />;
}

export const LeafIcon = Leaf;
export const HealthIcon = HeartPulse;
