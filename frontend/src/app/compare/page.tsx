"use client";
import Link from "next/link";
import { useQueries } from "@tanstack/react-query";
import { X } from "lucide-react";
import { ProductImage } from "@/components/products/product-image";
import { PriceNow } from "@/components/products/product-row";
import { PriceSpread } from "@/components/products/price-spread";
import { Button, cx, LinkButton, Notice, Skeleton } from "@/components/ui";
import { api } from "@/lib/api";
import { specText } from "@/lib/format";
import { useHydrated } from "@/lib/hooks";
import type { ProductDetail } from "@/lib/types";
import { useBuild } from "@/stores/build";

export default function Compare() {
  const { compare, toggleCompare, clearCompare } = useBuild(), hydrated = useHydrated();
  const results = useQueries({ queries: compare.map((c) => ({ queryKey: ["product", c.id], queryFn: () => api<ProductDetail>(`/products/${c.id}`) })) });
  if (!hydrated || results.some((r) => r.isLoading)) return <Skeleton className="h-96" />;
  const products = results.flatMap((r) => r.data ?? []);
  if (!products.length) return <><h1 className="mb-6 text-3xl font-bold tracking-tight">Сравнение</h1><Notice title="Сравнивать пока нечего" action={<LinkButton href="/catalog" variant="primary">Открыть каталог</LinkButton>}>Нажмите «Сравнить» у двух или более товаров одной категории. Поместится до четырёх.</Notice></>;
  const keys = [...new Map(products.flatMap((p) => p.specs.map((s) => [s.key, s.label] as const)))];
  return (
    <>
      <div className="mb-6 flex items-end justify-between gap-4"><h1 className="text-3xl font-bold tracking-tight">Сравнение</h1><Button variant="ghost" onClick={clearCompare}>Очистить</Button></div>
      <div className="-mx-4 overflow-x-auto px-4 sm:mx-0 sm:px-0" tabIndex={0} role="region" aria-label="Таблица сравнения">
        <table className="w-full table-fixed text-sm" style={{ minWidth: `${9 + products.length * 12}rem` }}>
          <colgroup><col className="w-36" />{products.map((p) => <col key={p.id} />)}</colgroup>
          <thead><tr className="align-top"><td />{products.map((p) => <th key={p.id} scope="col" className="space-y-3 px-3 pb-5 text-left font-normal">
            <div className="flex justify-between"><ProductImage product={p} className="size-20" /><button type="button" onClick={() => toggleCompare(p)} aria-label={`Убрать ${p.name}`} className="grid size-9 place-items-center text-muted hover:text-ink"><X size={16} /></button></div>
            <Link href={`/product/${p.slug}`} className="block text-base font-semibold hover:text-link">{p.name}</Link><PriceNow product={p} /><PriceSpread prices={p.offer_prices} /></th>)}</tr></thead>
          <tbody>{keys.map(([key, label]) => {
            const cells = products.map((p) => { const s = p.specs.find((x) => x.key === key); return s ? specText(s) : null; });
            const differs = new Set(cells).size > 1;
            return <tr key={key} className="border-t border-line"><th scope="row" className="py-3 pr-3 text-left font-normal text-muted">{label}</th>
              {cells.map((c, i) => <td key={i} className={cx("px-3 py-3", c === null ? "text-unknown" : differs ? "font-semibold" : "text-muted")}>{c ?? "Нет данных"}</td>)}</tr>;
          })}</tbody>
        </table>
      </div>
      {products.length > 1 && <p className="mt-4 text-sm text-muted">Жирным выделены характеристики, которые отличаются.</p>}
    </>
  );
}
