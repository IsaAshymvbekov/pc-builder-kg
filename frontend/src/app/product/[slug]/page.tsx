import type { Metadata } from "next";
import { notFound, permanentRedirect } from "next/navigation";
import { cache } from "react";
import { ProductView } from "@/components/products/product-view";
import { api, ApiError } from "@/lib/api";
import { kgs } from "@/lib/format";
import type { ProductDetail } from "@/lib/types";

type Props = { params: Promise<{ slug: string }> };
const load = cache(async (slug: string) => {
  try { return await api<ProductDetail>(`/products/${encodeURIComponent(slug)}`); }
  catch (e) { if (e instanceof ApiError && e.status === 404) notFound(); return null; }
});

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const p = await load((await params).slug);
  if (!p) return {};
  return { title: p.name, robots: p.is_demo ? { index: false } : undefined,
    description: p.best_offer ? `${p.name}: от ${kgs(p.best_offer.price_kgs)} в магазинах Кыргызстана.` : `${p.name}: характеристики и история цены.` };
}
export default async function Page({ params }: Props) {
  const { slug } = await params, p = await load(slug);
  if (p && p.slug !== slug) permanentRedirect(`/product/${p.slug}`); // merged duplicate or an id link
  return <ProductView slug={slug} />;
}
