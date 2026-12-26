"use client";
import Link from "next/link";
import { Plus } from "lucide-react";
import { useQuery } from "@tanstack/react-query";
import { CategoryIcon } from "@/components/products/category-icon";
import { PriceSpread } from "@/components/products/price-spread";
import { LinkButton, Notice, Skeleton } from "@/components/ui";
import { api } from "@/lib/api";
import { kgs, plural } from "@/lib/format";
import { useEvaluation, useMeta } from "@/lib/hooks";
import { pickHref } from "@/lib/suggest";
import type { ProductPage } from "@/lib/types";
import { categoryOne } from "@/locales/ru";

const START = ["cpu", "motherboard", "ram", "gpu", "ssd", "psu", "case", "cooler"];

export default function Home() {
  const { evaluation, hydrated } = useEvaluation();
  const meta = useMeta().data;
  const lines = evaluation?.lines ?? [];
  const cards = useQuery({ queryKey: ["home-gpu"], queryFn: () => api<ProductPage>("/products?category=gpu&available=true&page_size=4") });
  const total = meta?.categories.reduce((n, c) => n + c.count, 0);
  return (
    <div className="space-y-16">
      <section className="grid items-start gap-10 lg:grid-cols-[1fr_1.15fr] lg:gap-16 lg:pt-6">
        <div className="lg:sticky lg:top-28">
          <h1 className="text-4xl font-bold leading-[1.1] tracking-tight sm:text-5xl">Соберите компьютер, в котором всё подходит</h1>
          <p className="mt-5 max-w-md text-lg text-muted">Цены из магазинов Кыргызстана рядом, проверка совместимости сразу. Начните с любой детали.</p>
          <div className="mt-7 flex flex-wrap gap-3">
            <LinkButton href="/builder" variant="primary" className="px-6">{lines.length ? "Продолжить сборку" : "Начать сборку"}</LinkButton>
            <LinkButton href="/catalog">Сравнить цены</LinkButton>
          </div>
        </div>
        <ul className="divide-y divide-line rounded-panel border border-line bg-panel">
          {START.map((c) => {
            const line = lines.find((l) => l.product.category === c);
            return (
              <li key={c}><Link href={line ? "/builder" : pickHref(c, lines)} className="flex min-h-16 items-center gap-4 px-5 py-3 hover:bg-raised">
                <span className={line ? "text-link" : "text-muted"}><CategoryIcon category={c} /></span>
                <span className="min-w-0 flex-1"><span className={line ? "block text-sm text-muted" : "font-medium"}>{categoryOne[c]}</span>
                  {line && <span className="block truncate font-medium">{line.product.name}</span>}</span>
                {line?.line_total_kgs ? <span className="tabular-nums">{kgs(line.line_total_kgs)}</span> : hydrated && !line && <Plus size={18} className="text-muted" aria-hidden />}
              </Link></li>
            );
          })}
        </ul>
      </section>

      {total === 0 && <Notice title="Каталог пока пуст" action={<LinkButton href="/admin">Загрузить прайс-лист</LinkButton>}>
        Ни один магазин ещё не подключён. Товары появятся после импорта прайс-листа.</Notice>}

      {cards.isLoading ? <Skeleton className="h-48" /> : !!cards.data?.items.length && (
        <section>
          <div className="flex items-baseline justify-between gap-4"><h2 className="text-2xl font-semibold tracking-tight">Видеокарты: где дешевле</h2>
            <Link href="/catalog/gpu" className="shrink-0 text-link hover:underline">Все видеокарты</Link></div>
          <ul className="mt-5 grid gap-x-10 border-t border-line md:grid-cols-2">
            {cards.data.items.map((p) => (
              <li key={p.id} className="border-b border-line"><Link href={`/product/${p.slug}`} className="grid grid-cols-[1fr_auto] items-center gap-x-6 gap-y-2 py-4 hover:text-link">
                <span className="font-medium">{p.name}</span><span className="font-semibold tabular-nums">{p.best_offer && kgs(p.best_offer.price_kgs)}</span>
                <PriceSpread prices={p.offer_prices} className="col-span-2" /></Link></li>
            ))}
          </ul>
        </section>
      )}

      {!!total && (
        <section>
          <h2 className="text-2xl font-semibold tracking-tight">Каталог</h2>
          <ul className="mt-5 grid grid-cols-2 gap-x-8 sm:grid-cols-3 lg:grid-cols-4">
            {meta!.categories.filter((c) => c.count).map((c) => (
              <li key={c.slug} className="border-b border-line"><Link href={`/catalog/${c.slug}`} className="block py-4 hover:text-link">
                <span className="font-medium">{c.name}</span><span className="block text-sm text-muted">{c.count} {plural(c.count, "товар", "товара", "товаров")}</span></Link></li>
            ))}
          </ul>
        </section>
      )}
    </div>
  );
}
