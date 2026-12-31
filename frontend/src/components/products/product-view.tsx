"use client";
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import { useEffect } from "react";
import { Plus, Scale } from "lucide-react";
import { PriceHistory } from "@/components/charts/price-history";
import { Button, ErrorNotice, Notice, Skeleton } from "@/components/ui";
import { api } from "@/lib/api";
import { count } from "@/lib/count";
import { kgs, specText } from "@/lib/format";
import { useMeta } from "@/lib/hooks";
import type { ProductDetail, ProductPage } from "@/lib/types";
import { useBuild } from "@/stores/build";
import { PRICE_NOTE } from "@/components/builder/summary";
import { OffersTable } from "./offers-table";
import { PriceSpread } from "./price-spread";
import { ProductImage } from "./product-image";
import { PriceNow } from "./product-row";

function SameChip({ product }: { product: ProductDetail }) {
  const chip = product.specs.find((s) => s.key === "gpu_chip")?.value;
  const { data } = useQuery({ queryKey: ["chip", chip], enabled: !!chip,
    queryFn: () => api<ProductPage>(`/products?category=gpu&available=true&sort=price_asc&page_size=7&gpu_chip=${encodeURIComponent(String(chip))}`) });
  const others = data?.items.filter((p) => p.id !== product.id) ?? [];
  if (!others.length) return null;
  return (
    <section><h2 className="text-xl font-semibold">Другие карты на {String(chip)}</h2>
      <p className="mt-1 text-sm text-muted">Чип тот же, но длина, охлаждение и питание отличаются.</p>
      <ul className="mt-3">{others.map((p) => <li key={p.id} className="border-b border-line last:border-0"><Link href={`/product/${p.slug}`} className="flex justify-between gap-4 py-3 hover:text-link">
        <span>{p.name}</span><span className="shrink-0 tabular-nums">{p.best_offer && kgs(p.best_offer.price_kgs)}</span></Link></li>)}</ul></section>
  );
}

export function ProductView({ slug }: { slug: string }) {
  const router = useRouter(), meta = useMeta().data;
  const { data: p, error, refetch } = useQuery({ queryKey: ["product", slug], queryFn: () => api<ProductDetail>(`/products/${slug}`) });
  const { items, add, compare, toggleCompare } = useBuild();
  useEffect(() => { if (p) count("product", p.slug); }, [p?.slug]);
  if (error) return <ErrorNotice error={error} retry={() => refetch()} />;
  if (!p) return <Skeleton className="h-[32rem]" />;
  const cat = meta?.categories.find((c) => c.slug === p.category), item = items.find((i) => i.product_id === p.id);
  const comparing = compare.some((c) => c.id === p.id);
  return (
    <div className="grid gap-10 lg:grid-cols-[minmax(0,1fr)_21rem] lg:gap-14">
      <div className="min-w-0 space-y-12">
        <header className="flex flex-col gap-6 sm:flex-row">
          <ProductImage product={p} className="size-32 sm:size-44" />
          <div className="min-w-0">
            <Link href={`/catalog/${p.category}`} className="text-sm text-link hover:underline">{cat?.name}</Link>
            <h1 className="mt-1 text-3xl font-bold tracking-tight">{p.name}</h1>
            {p.manufacturer_part_number && <p className="mt-2 text-sm text-muted">Артикул производителя: {p.manufacturer_part_number}</p>}
            <div className="mt-5"><PriceNow product={p} big /></div>
            <PriceSpread prices={p.offer_prices} className="mt-3 max-w-xs" />
            <div className="mt-5 flex flex-wrap gap-3">
              {cat?.in_builder && <Button variant="primary" onClick={() => { if (!item) add(p); router.push("/builder"); }}>{item ? "Открыть сборку" : <><Plus size={16} aria-hidden />В сборку</>}</Button>}
              <Button aria-pressed={comparing} onClick={() => toggleCompare(p)}><Scale size={16} aria-hidden />{comparing ? "В сравнении" : "Сравнить"}</Button>
            </div>
          </div>
        </header>
        <section><h2 className="text-xl font-semibold">Цены в магазинах</h2>
          <p className="mt-1 text-sm text-muted">{PRICE_NOTE}</p>
          {p.offers.length ? <OffersTable offers={p.offers} chosen={item?.offer_id} onChoose={cat?.in_builder ? (o) => { add(p, { offer_id: o.id }); } : undefined} />
            : <div className="mt-4"><Notice title="Предложений нет">Ни один подключённый магазин сейчас не продаёт этот товар.</Notice></div>}</section>
        {p.offers.length > 0 && <section><h2 className="mb-4 text-xl font-semibold">История цены</h2><PriceHistory slug={slug} /></section>}
        <SameChip product={p} />
      </div>
      <aside>
        <h2 className="text-xl font-semibold">Характеристики</h2>
        <dl className="mt-3">{p.specs.map((s) => <div key={s.key} className="flex justify-between gap-6 border-b border-line py-2.5 text-sm"><dt className="text-muted">{s.label}</dt><dd className="text-right">{specText(s)}</dd></div>)}</dl>
        {p.missing_specs.length > 0 && <div className="mt-5 text-sm text-muted"><p className="font-medium text-ink">Для проверки совместимости не хватает</p>
          <p className="mt-1">{p.missing_specs.map((m) => m.label).join(", ")}</p></div>}
      </aside>
    </div>
  );
}
