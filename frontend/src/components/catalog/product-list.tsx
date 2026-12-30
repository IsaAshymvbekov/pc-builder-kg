"use client";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { SlidersHorizontal, X } from "lucide-react";
import { ProductRow } from "@/components/products/product-row";
import { Button, cx, ErrorNotice, LinkButton, Notice, Skeleton } from "@/components/ui";
import { api } from "@/lib/api";
import { plural } from "@/lib/format";
import { useHydrated, useMeta } from "@/lib/hooks";
import type { Facets, Product, ProductPage, Verdict } from "@/lib/types";
import { categoryOne, cooler } from "@/locales/ru";
import { useBuild } from "@/stores/build";
import { Filters } from "./filters";

const UI_ONLY = ["pick", "replace"];

export function ProductList({ category }: { category?: string }) {
  const params = new URLSearchParams(useSearchParams().toString());
  const router = useRouter(), path = usePathname(), hydrated = useHydrated();
  const { items, add } = useBuild();
  const meta = useMeta().data;
  const picking = params.has("pick"), replace = params.get("replace");

  const query = new URLSearchParams([...params].filter(([k]) => !UI_ONLY.includes(k)));
  if (category) query.set("category", category);
  const list = useQuery({ queryKey: ["products", query.toString()], queryFn: () => api<ProductPage>(`/products?${query}`), placeholderData: keepPreviousData });
  const facets = useQuery({ queryKey: ["facets", category], queryFn: () => api<Facets>(`/categories/${category}/facets`), enabled: !!category });

  const ids = list.data?.items.map((p) => p.id) ?? [];
  const others = items.filter((i) => i.product_id !== replace);
  const inBuilder = !!meta?.categories.find((c) => c.slug === category)?.in_builder;
  const verdicts = useQuery({
    queryKey: ["candidates", category, ids, others],
    queryFn: () => api<Record<string, Verdict>>("/builds/candidates", { body: { category, candidate_ids: ids,
      items: others.map(({ product_id, quantity }) => ({ product_id, quantity })) } }),
    enabled: hydrated && inBuilder && others.length > 0 && ids.length > 0,
  });

  const go = (p: URLSearchParams) => router.replace(`${path}?${p}`, { scroll: false });
  const change = (key: string, values: string[]) => {
    const p = new URLSearchParams(params);
    p.delete(key); p.delete("page");
    values.forEach((v) => p.append(key, v));
    go(p);
  };
  const reset = () => go(new URLSearchParams([...params].filter(([k]) => UI_ONLY.includes(k) || k === "q" || k === "sort")));
  const select = (p: Product) => {
    if (items.some((i) => i.product_id === p.id) && !picking) return router.push("/builder");
    add(p, { replace });
    if (picking) router.push("/builder");
  };

  const chips = [...params].filter(([k]) => ![...UI_ONLY, "q", "sort", "page"].includes(k)).map(([k, v]) => {
    const spec = facets.data?.specs.find((f) => f.key === k || `${f.key}_min` === k || `${f.key}_max` === k);
    const label = k === "brand" ? "" : k.startsWith("price_") ? "Цена" : spec?.label ?? "";
    const side = k.endsWith("_min") ? "от " : k.endsWith("_max") ? "до " : "";
    const value = k === "available" ? "С актуальной ценой" : v === "true" ? "есть" : v === "false" ? "нет" : cooler[v] ?? v;
    return { k, v, text: [label && `${label}:`, side + value].filter(Boolean).join(" ") };
  });
  const data = list.data, pages = data ? Math.ceil(data.total / data.page_size) : 0, page = data?.page ?? 1;
  const filters = facets.data && <Filters facets={facets.data} params={params} change={change} />;

  return (
    <div className={category ? "grid gap-8 lg:grid-cols-[15rem_minmax(0,1fr)]" : ""}>
      {category && <>
        <details className="rounded-panel border border-line bg-panel lg:hidden"><summary className="flex min-h-12 items-center gap-2 px-4 font-medium"><SlidersHorizontal size={16} aria-hidden />Фильтры{chips.length > 0 && <span className="text-link">{chips.length}</span>}</summary><div className="px-4 pb-4 pt-2">{filters}</div></details>
        <aside aria-label="Фильтры" className="hidden lg:block">{filters ?? <Skeleton className="h-96" />}</aside>
      </>}
      <div className="min-w-0">
        <div className="flex flex-wrap items-center gap-3">
          <p className="mr-auto text-sm text-muted" role="status">{data && `${data.total} ${plural(data.total, "товар", "товара", "товаров")}`}</p>
          <select aria-label="Сортировка" value={params.get("sort") ?? "top"} onChange={(e) => change("sort", [e.target.value])} className="field w-auto">
            <option value="top">Сначала топовые</option><option value="price_asc">Сначала дешёвые</option><option value="price_desc">Сначала дорогие</option>
            <option value="name">По названию</option><option value="new">Недавно добавленные</option>
          </select>
        </div>
        {chips.length > 0 && <div className="mt-3 flex flex-wrap items-center gap-2">
          {chips.map((c) => <button key={c.k + c.v} type="button" aria-label={`Убрать фильтр ${c.text}`} onClick={() => change(c.k, params.getAll(c.k).filter((v) => v !== c.v))}
            className="flex min-h-8 items-center gap-1.5 rounded-control bg-raised px-2.5 text-sm hover:text-link">{c.text}<X size={14} aria-hidden /></button>)}
          <button type="button" onClick={reset} className="px-1 text-sm text-link">Сбросить</button>
        </div>}
        {list.error ? <div className="mt-6"><ErrorNotice error={list.error} retry={() => list.refetch()} /></div>
          : !data ? <div className="mt-4 space-y-4">{[1, 2, 3, 4].map((i) => <Skeleton key={i} className="h-24" />)}</div>
          : !data.items.length ? <div className="mt-6">{chips.length
              ? <Notice title="Под эти фильтры ничего не подошло" action={<Button onClick={reset}>Сбросить фильтры</Button>}>Уберите один из фильтров. Товары без нужной характеристики в выдачу не попадают.</Notice>
              : params.get("q") ? <Notice title={`По запросу «${params.get("q")}» ничего нет`} action={<LinkButton href="/catalog">Открыть каталог</LinkButton>}>Попробуйте короче: например, «4060» или «7600».</Notice>
              : <Notice title="В этой категории пока нет товаров">{category && categoryOne[category] ? `${categoryOne[category]}: ` : ""}товары появятся после импорта прайс-листа магазина.</Notice>}</div>
          : <ul className={cx("mt-4 space-y-3", list.isPlaceholderData && "opacity-60")}>{data.items.map((p) => <ProductRow key={p.id} product={p} verdict={verdicts.data?.[p.id]} onSelect={select}
              selectable={!!meta?.categories.find((c) => c.slug === p.category)?.in_builder} />)}</ul>}
        {pages > 1 && <nav aria-label="Страницы" className="mt-6 flex items-center justify-center gap-4">
          <Button disabled={page <= 1} onClick={() => { change("page", [String(page - 1)]); scrollTo(0, 0); }}>Назад</Button>
          <span className="text-sm text-muted">{page} из {pages}</span>
          <Button disabled={page >= pages} onClick={() => { change("page", [String(page + 1)]); scrollTo(0, 0); }}>Вперёд</Button></nav>}
      </div>
    </div>
  );
}
