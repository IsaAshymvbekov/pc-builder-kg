"use client";
import { ExternalLink } from "lucide-react";
import { Button, cx } from "@/components/ui";
import { ago, kgs } from "@/lib/format";
import type { Offer } from "@/lib/types";
import { availabilityLabel, conditionLabel, freshnessLabel } from "@/locales/ru";

export function OffersTable({ offers, chosen, onChoose }: { offers: Offer[]; chosen?: string | null; onChoose?: (o: Offer) => void }) {
  const best = offers.find((o) => o.is_valid);
  return (
    <ul>
      {offers.map((o) => (
        <li key={o.id} className={cx("grid grid-cols-[1fr_auto] items-center gap-x-4 gap-y-3 border-b border-line py-4 last:border-0 sm:grid-cols-[1fr_9rem_auto]", !o.is_valid && "text-muted")}>
          <div>
            <p className="font-medium">{o.store_name}{o.condition !== "new" && <span className="ml-2 text-sm text-warn">{conditionLabel[o.condition]}</span>}</p>
            <p className="mt-0.5 text-sm text-muted">{availabilityLabel[o.availability]}. {o.freshness === "fresh" ? "Проверено" : `${freshnessLabel[o.freshness]}, проверено`} {ago(o.last_checked_at)}</p>
          </div>
          <div className="text-right">
            <p className={cx("text-lg tabular-nums", o.is_valid ? "font-semibold" : "")}>{kgs(o.price_kgs)}</p>
            {o.old_price_kgs && <p className="text-sm text-muted line-through">{kgs(o.old_price_kgs)}</p>}
            {o.is_valid && best && o.id !== best.id && Number(o.price_kgs) > Number(best.price_kgs) && <p className="text-sm text-muted">+{kgs(Number(o.price_kgs) - Number(best.price_kgs))}</p>}
          </div>
          <div className="col-span-2 flex gap-2 sm:col-span-1 sm:justify-end">
            {onChoose && o.can_choose && <Button variant={chosen === o.id ? "quiet" : o.id === best?.id ? "primary" : "quiet"} aria-pressed={chosen === o.id} onClick={() => onChoose(o)} aria-label={`Взять в ${o.store_name}`}>{chosen === o.id ? "Выбрано" : "Взять здесь"}</Button>}
            {o.product_url && <a href={o.product_url} target="_blank" rel="noopener noreferrer nofollow" className="inline-flex min-h-10 items-center gap-1.5 px-2 text-sm text-link hover:underline">В магазин<ExternalLink size={14} aria-hidden /></a>}
          </div>
        </li>
      ))}
    </ul>
  );
}
