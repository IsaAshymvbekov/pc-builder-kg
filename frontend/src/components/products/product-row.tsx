"use client";
import Link from "next/link";
import { Check, Plus, Scale } from "lucide-react";
import { Button, cx, STATUS_COLOR, StatusIcon } from "@/components/ui";
import { ago, keySpecs, kgs, shortSpec } from "@/lib/format";
import type { Product, Verdict } from "@/lib/types";
import { availabilityLabel, compatibilityLabel } from "@/locales/ru";
import { useBuild } from "@/stores/build";
import { PriceSpread } from "./price-spread";
import { ProductImage } from "./product-image";

export function PriceNow({ product, big }: { product: Product; big?: boolean }) {
  const { best_offer: best, last_known: last } = product;
  if (best) return (
    <div>
      <p className={cx("display font-semibold tabular-nums", big ? "text-4xl" : "text-2xl")}>{kgs(best.price_kgs)}</p>
      <p className="mt-0.5 text-sm text-muted">{best.store_name}, {ago(best.last_checked_at)}</p>
    </div>
  );
  return (
    <div className="text-sm text-muted">
      <p className="font-medium text-ink">Актуальной цены нет</p>
      {last && <p className="mt-0.5">{availabilityLabel[last.availability]}. Последняя цена {kgs(last.price_kgs)}, {last.store_name}, {ago(last.last_checked_at)}</p>}
    </div>
  );
}

export function ProductRow({ product, verdict, selectable, onSelect }: {
  product: Product; verdict?: Verdict; selectable: boolean; onSelect: (p: Product) => void;
}) {
  const inBuild = useBuild((s) => s.items.some((i) => i.product_id === product.id));
  const comparing = useBuild((s) => s.compare.some((c) => c.id === product.id));
  const toggleCompare = useBuild((s) => s.toggleCompare);
  const href = `/product/${product.slug}`;
  return (
    <li className="grid gap-4 rounded-panel bg-panel p-4 md:grid-cols-[minmax(0,1fr)_14rem_9rem] md:gap-6">
      <div className="flex min-w-0 gap-4">
        <ProductImage product={product} className="size-20 sm:size-28" />
        <div className="min-w-0">
          <Link href={href} className="text-base font-semibold hover:text-link sm:text-lg">{product.name}</Link>
          <ul className="mt-1.5 flex flex-wrap gap-x-4 gap-y-1 text-sm text-muted">
            {keySpecs(product.category, product.specs).map((s) => <li key={s.key} title={s.label}>{shortSpec(s)}</li>)}
          </ul>
          {verdict && verdict.status !== "not_checked" && (
            <div className="mt-2.5 flex gap-2 text-sm">
              <StatusIcon status={verdict.status} />
              <p><span className={cx("font-medium", STATUS_COLOR[verdict.status])}>{compatibilityLabel[verdict.status]}{verdict.status === "compatible" && " к вашей сборке"}</span>
                {verdict.reasons[0] && <span className="text-muted">. {verdict.reasons[0]}</span>}</p>
            </div>
          )}
        </div>
      </div>
      <div className="space-y-2"><PriceNow product={product} /><PriceSpread prices={product.offer_prices} /></div>
      <div className="flex gap-2 md:flex-col">
        {selectable && (
          <Button variant={inBuild ? "quiet" : "primary"} className="flex-1 md:flex-none" onClick={() => onSelect(product)} aria-label={`${inBuild ? "В сборке" : "В сборку"}: ${product.name}`}>
            {inBuild ? <Check size={16} aria-hidden /> : <Plus size={16} aria-hidden />}{inBuild ? "В сборке" : "В сборку"}
          </Button>
        )}
        <Button variant="ghost" aria-pressed={comparing} onClick={() => toggleCompare(product)} className={cx(comparing && "text-link")} aria-label={`Сравнить ${product.name}`}>
          <Scale size={16} aria-hidden />{comparing ? "В сравнении" : "Сравнить"}
        </Button>
      </div>
    </li>
  );
}
