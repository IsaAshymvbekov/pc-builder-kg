"use client";
import { useState } from "react";
import { cx } from "@/components/ui";
import type { Facets } from "@/lib/types";
import { cooler } from "@/locales/ru";

type Change = (key: string, values: string[]) => void;

function Range({ name, label, params, change, min, max }: {
  name: string; label: string; params: URLSearchParams; change: Change; min: number | null; max: number | null;
}) {
  const box = (side: "min" | "max", hint: number | null) => {
    const key = `${name}_${side}`, value = params.get(key) ?? "";
    return <input key={key + value} type="number" min={0} inputMode="numeric" defaultValue={value} className="field"
      placeholder={hint === null ? "" : `${side === "min" ? "от" : "до"} ${Math.round(hint)}`} aria-label={`${label} ${side === "min" ? "от" : "до"}`}
      onBlur={(e) => e.target.value !== value && change(key, e.target.value ? [e.target.value] : [])}
      onKeyDown={(e) => e.key === "Enter" && e.currentTarget.blur()} />;
  };
  return <div className="flex gap-2">{box("min", min)}{box("max", max)}</div>;
}

function Choices({ name, values, params, change, text }: {
  name: string; values: { value: string; count: number }[]; params: URLSearchParams; change: Change; text: (v: string) => string;
}) {
  const [all, setAll] = useState(false);
  const chosen = params.getAll(name);
  const shown = all ? values : values.filter((v, i) => i < 7 || chosen.includes(v.value));
  return (
    <div className="space-y-0.5">
      {shown.map((v) => (
        <label key={v.value} className="flex min-h-8 cursor-pointer items-center gap-2.5 text-sm hover:text-link">
          <input type="checkbox" className="size-4 accent-accent" checked={chosen.includes(v.value)}
            onChange={(e) => change(name, e.target.checked ? [...chosen, v.value] : chosen.filter((c) => c !== v.value))} />
          <span className="flex-1">{text(v.value)}</span><span className="tabular-nums text-muted">{v.count}</span>
        </label>
      ))}
      {values.length > shown.length && <button type="button" onClick={() => setAll(true)} className="py-1 text-sm text-link">Показать все {values.length}</button>}
    </div>
  );
}

export function Filters({ facets, params, change, className }: { facets: Facets; params: URLSearchParams; change: Change; className?: string }) {
  const group = (label: string, body: React.ReactNode) =>
    <fieldset key={label} className="border-t border-line py-4 first:border-0 first:pt-0"><legend className="float-left mb-2 w-full text-sm font-semibold">{label}</legend><div className="clear-both">{body}</div></fieldset>;
  const num = (v: string | null) => (v === null ? null : Number(v));
  return (
    <div className={cx(className)}>
      {group("Цена, сом", <Range name="price" label="Цена" params={params} change={change} min={num(facets.price_min)} max={num(facets.price_max)} />)}
      {group("Наличие", <label className="flex min-h-8 cursor-pointer items-center gap-2.5 text-sm"><input type="checkbox" className="size-4 accent-accent"
        checked={params.get("available") === "true"} onChange={(e) => change("available", e.target.checked ? ["true"] : [])} />Только с актуальной ценой</label>)}
      {facets.brands.length > 1 && group("Бренд", <Choices name="brand" values={facets.brands} params={params} change={change} text={(v) => v} />)}
      {facets.specs.map((f) => {
        const ranged = f.kind === "range" || params.has(`${f.key}_min`) || params.has(`${f.key}_max`);
        const nums = f.values.map((v) => Number(v.value));
        return group(f.unit ? `${f.label}, ${f.unit}` : f.label, ranged
          ? <Range name={f.key} label={f.label} params={params} change={change} min={f.min ?? Math.min(...nums)} max={f.max ?? Math.max(...nums)} />
          : <Choices name={f.key} values={f.values} params={params} change={change}
              text={(v) => (f.kind === "bool" ? (v === "true" ? "Есть" : "Нет") : cooler[v] ?? v)} />);
      })}
    </div>
  );
}
