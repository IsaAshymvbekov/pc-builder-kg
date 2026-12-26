"use client";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Suspense } from "react";
import { ProductList } from "@/components/catalog/product-list";
import { CategoryIcon } from "@/components/products/category-icon";
import { ErrorNotice, Skeleton } from "@/components/ui";
import { plural } from "@/lib/format";
import { useMeta } from "@/lib/hooks";

function Catalog() {
  const q = useSearchParams().get("q"), meta = useMeta();
  if (q) return <><h1 className="mb-6 text-3xl font-bold tracking-tight">Поиск: {q}</h1><ProductList /></>;
  return (
    <>
      <h1 className="text-3xl font-bold tracking-tight">Каталог</h1>
      {meta.error ? <div className="mt-6"><ErrorNotice error={meta.error} retry={() => meta.refetch()} /></div> : !meta.data ? <Skeleton className="mt-6 h-80" /> :
        <ul className="mt-6 grid gap-x-10 sm:grid-cols-2 lg:grid-cols-3">{meta.data.categories.map((c) => (
          <li key={c.slug} className="border-b border-line"><Link href={`/catalog/${c.slug}`} className="flex items-center gap-4 py-5 hover:text-link">
            <span className="text-muted"><CategoryIcon category={c.slug} size={26} /></span>
            <span><span className="block font-medium">{c.name}</span><span className="text-sm text-muted">{c.count ? `${c.count} ${plural(c.count, "товар", "товара", "товаров")}` : "Пока пусто"}</span></span></Link></li>))}</ul>}
    </>
  );
}
export default function Page() { return <Suspense fallback={<Skeleton className="h-96" />}><Catalog /></Suspense>; }
