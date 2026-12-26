"use client";
import { kgs, plural } from "@/lib/format";
import type { Evaluation } from "@/lib/types";

export function Totals({ evaluation: e }: { evaluation: Evaluation }) {
  const priced = e.lines.length - e.unpriced;
  return (
    <div>
      <p className="text-sm text-muted">Итого</p>
      <p className="display text-4xl font-semibold tabular-nums tracking-tight">{kgs(e.total_kgs)}</p>
      {e.unpriced > 0 && <p className="mt-1 text-sm text-warn">Без {e.unpriced} {plural(e.unpriced, "детали", "деталей", "деталей")}: нет актуальной цены</p>}
      {e.store_totals.length > 1 && <div className="mt-4 border-t border-line pt-4 text-sm"><p className="font-medium">Если покупать в одном магазине</p>
        <ul className="mt-2 space-y-1.5">{e.store_totals.slice(0, 4).map((s) => <li key={s.store_name} className="flex justify-between gap-4"><span className="text-muted">{s.store_name}{s.covered < priced && `, ${s.covered} из ${priced}`}</span><span className="tabular-nums">{kgs(s.total_kgs)}</span></li>)}</ul></div>}
    </div>
  );
}
