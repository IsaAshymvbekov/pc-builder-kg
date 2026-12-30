"use client";
import Link from "next/link";
import { useOpenPlan } from "@/components/auto-build/open-plan";
import { PriceSpread } from "@/components/products/price-spread";
import { ProductImage } from "@/components/products/product-image";
import { Button, cx, Panel, STATUS_COLOR, StatusIcon } from "@/components/ui";
import { kgs } from "@/lib/format";
import type { Product, Showcase } from "@/lib/types";
import { categoryOne, verdictTitle } from "@/locales/ru";

const REST = ["motherboard", "ram", "ssd", "psu", "cooler", "case"];

export function TopBuilds({ builds }: { builds: Showcase["builds"] }) {
  const open = useOpenPlan();
  if (!builds.length) return null;
  return (
    <section aria-label="Готовые сборки">
      <h2 className="text-2xl font-semibold tracking-tight">Самые мощные сборки из наличия</h2>
      <p className="mt-2 max-w-prose text-muted">Собраны из деталей, которые сейчас продаются. Результат проверки совместимости указан у каждой, любую деталь можно заменить.</p>
      <ul className={cx("mt-5 grid gap-5", builds.length === 2 ? "lg:grid-cols-2" : builds.length > 2 && "lg:grid-cols-3")}>
        {builds.map(({ title, budget_kgs, resolution, plan }) => {
          const e = plan.evaluation, line = (c: string) => e.lines.find((l) => l.product.category === c);
          const gpu = line("gpu"), cpu = line("cpu"), budget = budget_kgs ? Number(budget_kgs) : 0;
          return (
            <li key={title}><Panel className="flex h-full flex-col p-5">
              {gpu && <ProductImage product={gpu.product} className="aspect-[16/9] w-full" />}
              <p className="mt-4 text-sm text-muted">{budget > 0 ? `Для игр, до ${kgs(budget)}` : "Лучшее, что есть в наличии"}</p>
              <h3 className="text-xl font-semibold">{title}</h3>
              <p className="mt-3 font-medium">{gpu?.product.name}</p><p className="font-medium">{cpu?.product.name}</p>
              <dl className="mt-3 flex-1 space-y-1.5 border-t border-line pt-3 text-sm">{REST.map((c) => line(c)).filter((l) => !!l).map((l) => (
                <div key={l.product.id} className="grid grid-cols-[7.5rem_minmax(0,1fr)] gap-2"><dt className="text-muted">{categoryOne[l.product.category]}</dt><dd className="line-clamp-2">{l.product.name}{l.quantity > 1 && `, ${l.quantity}\u00a0шт.`}</dd></div>))}</dl>
              <p className="mt-4 flex items-center gap-2 text-sm"><StatusIcon status={e.compatibility.status} /><span className={STATUS_COLOR[e.compatibility.status]}>{verdictTitle[e.compatibility.status]}</span></p>
              <p className="display mt-3 text-3xl font-semibold tabular-nums">{kgs(e.total_kgs)}</p>
              <Button variant="primary" className="mt-4 w-full" onClick={() => open(plan)} aria-label={`Открыть в конфигураторе: ${title}`}>Открыть в конфигураторе</Button>
              {budget > 0 && <Link href={`/auto-build?budget=${budget}&resolution=${resolution}`} className="mt-3 text-center text-sm text-link hover:underline">Другие варианты за эту сумму</Link>}
            </Panel></li>
          );
        })}
      </ul>
    </section>
  );
}

export function TopParts({ title, href, all, products }: { title: string; href: string; all: string; products: Product[] }) {
  if (!products.length) return null;
  return (
    <section aria-label={title}>
      <div className="flex items-baseline justify-between gap-4"><h2 className="text-2xl font-semibold tracking-tight">{title}</h2>
        <Link href={href} className="shrink-0 text-link hover:underline">{all}</Link></div>
      <ul className="mt-5 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        {products.map((p) => (
          <li key={p.id}><Link href={`/product/${p.slug}`} className="flex h-full flex-col rounded-panel bg-panel p-4 hover:bg-raised">
            <ProductImage product={p} className="aspect-[4/3] w-full" />
            <span className="mt-4 flex-1 font-medium">{p.name}</span><span className="display mt-2 text-2xl font-semibold tabular-nums">{p.best_offer && kgs(p.best_offer.price_kgs)}</span>
            <PriceSpread prices={p.offer_prices} className="mt-2" /></Link></li>
        ))}
      </ul>
    </section>
  );
}
