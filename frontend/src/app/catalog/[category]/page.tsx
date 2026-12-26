"use client";
import Link from "next/link";
import { notFound, useParams, useSearchParams } from "next/navigation";
import { Suspense } from "react";
import { ProductList } from "@/components/catalog/product-list";
import { Skeleton } from "@/components/ui";
import { useMeta } from "@/lib/hooks";

function Category() {
  const { category } = useParams<{ category: string }>(), meta = useMeta().data, picking = useSearchParams().has("pick");
  const found = meta?.categories.find((c) => c.slug === category);
  if (meta && !found) notFound();
  return (
    <>
      <Link href={picking ? "/builder" : "/catalog"} className="text-sm text-link hover:underline">{picking ? "Вернуться к сборке" : "Каталог"}</Link>
      <h1 className="mb-6 mt-1 min-h-9 text-3xl font-bold tracking-tight">{found?.name}</h1>
      <ProductList key={category} category={category} />
    </>
  );
}
export default function Page() { return <Suspense fallback={<Skeleton className="h-96" />}><Category /></Suspense>; }
