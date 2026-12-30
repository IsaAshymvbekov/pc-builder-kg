"use client";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import { CaseView } from "@/components/builder/case-view";
import { PartArt } from "@/components/products/part-art";
import { ProductImage } from "@/components/products/product-image";
import { PriceSpread } from "@/components/products/price-spread";
import { Button, LinkButton, Notice, Skeleton } from "@/components/ui";
import { api } from "@/lib/api";
import { kgs, plural } from "@/lib/format";
import { useEvaluation, useMeta } from "@/lib/hooks";
import { pickHref } from "@/lib/suggest";
import type { ProductPage } from "@/lib/types";
import { categoryOne } from "@/locales/ru";

const START = ["cpu", "motherboard", "ram", "gpu", "ssd", "psu", "case", "cooler"];

/** Before the first choice the picture shows where all this is heading. */
const SHOWCASE = [...START, "fan", "hdd"];

export default function Home() {
  const { evaluation } = useEvaluation(), router = useRouter();
  const meta = useMeta().data;
  const lines = evaluation?.lines ?? [];
  const href = (c: string) => (lines.some((l) => l.product.category === c) ? "/builder" : pickHref(c, lines));
  const cards = useQuery({ queryKey: ["home-gpu"], queryFn: () => api<ProductPage>("/products?category=gpu&available=true&page_size=4") });
  const total = meta?.categories.reduce((n, c) => n + c.count, 0);
  return (
    <div className="space-y-16">
      <section className="bench overflow-hidden rounded-panel border border-line">
        <div className="grid items-center gap-8 px-5 pt-8 sm:px-10 lg:grid-cols-[1.05fr_1fr] lg:pt-10">
          <div className="lg:pb-10">
            <h1 className="text-4xl font-semibold leading-[1.08] tracking-tight sm:text-6xl">Соберите компьютер, в котором всё подходит</h1>
            <p className="mt-5 max-w-md text-lg text-muted">Цены магазинов Кыргызстана рядом. Совместимость проверяем сразу. Готовый заказ отправляем в магазин.</p>
            <form className="mt-8 max-w-md" onSubmit={(e) => { e.preventDefault(); router.push(`/auto-build?budget=${new FormData(e.currentTarget).get("budget")}`); }}>
              <label htmlFor="budget" className="font-medium">Сколько готовы потратить?</label>
              <div className="mt-2 flex flex-col gap-2 sm:flex-row"><div className="relative flex-1"><input id="budget" name="budget" type="number" inputMode="numeric" min={5000} max={5000000} required placeholder="Например, 100000" className="field h-12 pr-14 text-base" /><span className="pointer-events-none absolute right-4 top-3 text-muted">сом</span></div>
                <Button type="submit" variant="primary" className="min-h-12 px-6 text-base">Подобрать ПК</Button></div>
            </form>
            <div className="mt-4 flex flex-wrap gap-3">
              <LinkButton href="/builder">{lines.length ? "Продолжить сборку" : "Собрать самому"}</LinkButton>
              <LinkButton href="/catalog" variant="ghost">Сравнить цены</LinkButton>
            </div>
          </div>
          <CaseView chosen={lines.length ? lines.map((l) => l.product.category) : SHOWCASE} onPick={(c) => router.push(href(c))} className="mx-auto w-full max-w-md" />
        </div>
        <ul className="mt-6 grid grid-cols-2 gap-px border-t border-line bg-line sm:grid-cols-4 lg:mt-2">
          {START.map((c) => {
            const line = lines.find((l) => l.product.category === c);
            return (
              <li key={c} className="bg-panel"><Link href={href(c)} className="flex h-full flex-col gap-3 px-4 py-4 sm:flex-row sm:items-center hover:bg-raised">
                <PartArt category={c} className="size-11 shrink-0" />
                <span className="min-w-0"><span className={line ? "block text-sm text-muted" : "block text-sm font-medium"}>{categoryOne[c]}</span>
                  {line ? <span className="block truncate text-sm font-medium">{line.product.name}</span> : <span className="block text-sm text-muted">Выбрать</span>}</span>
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
          <ul className="mt-5 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            {cards.data.items.map((p) => (
              <li key={p.id}><Link href={`/product/${p.slug}`} className="flex h-full flex-col rounded-panel bg-panel p-4 hover:bg-raised">
                <ProductImage product={p} className="aspect-[4/3] w-full" />
                <span className="mt-4 flex-1 font-medium">{p.name}</span><span className="display mt-2 text-2xl font-semibold tabular-nums">{p.best_offer && kgs(p.best_offer.price_kgs)}</span>
                <PriceSpread prices={p.offer_prices} className="mt-2" /></Link></li>
            ))}
          </ul>
        </section>
      )}

      {!!total && (
        <section>
          <h2 className="text-2xl font-semibold tracking-tight">Каталог</h2>
          <ul className="mt-5 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            {meta!.categories.filter((c) => c.count).map((c) => (
              <li key={c.slug}><Link href={`/catalog/${c.slug}`} className="flex items-center gap-4 rounded-panel bg-panel p-4 hover:bg-raised"><PartArt category={c.slug} className="size-14 shrink-0" />
                <span><span className="font-medium">{c.name}</span><span className="block text-sm text-muted">{c.count} {plural(c.count, "товар", "товара", "товаров")}</span></span></Link></li>
            ))}
          </ul>
        </section>
      )}
    </div>
  );
}
