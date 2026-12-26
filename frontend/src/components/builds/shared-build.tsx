"use client";
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import { CompatibilityReport } from "@/components/builder/compatibility";
import { CaseView } from "@/components/builder/case-view";
import { Order } from "@/components/builder/order";
import { Totals } from "@/components/builder/summary";
import { ProductImage } from "@/components/products/product-image";
import { Button, ErrorNotice, Panel, Skeleton } from "@/components/ui";
import { api } from "@/lib/api";
import { ago, kgs } from "@/lib/format";
import type { SavedBuild } from "@/lib/types";
import { categoryOne } from "@/locales/ru";
import { useBuild } from "@/stores/build";

export function SharedBuild({ token }: { token: string }) {
  const router = useRouter(), { load, mine, items } = useBuild();
  const { data: b, error, refetch } = useQuery({ queryKey: ["shared", token], queryFn: () => api<SavedBuild>(`/builds/shared/${token}`) });
  if (error) return <ErrorNotice error={error} retry={() => refetch()} />;
  if (!b) return <Skeleton className="h-[32rem]" />;
  const own = mine.some((m) => m.id === b.id), diff = Number(b.evaluation.total_kgs) - Number(b.saved_total_kgs);
  const open = () => {
    if (items.length && !confirm("Заменить детали, которые сейчас в конфигураторе?")) return;
    load(b.evaluation.lines.map((l) => ({ product_id: l.product.id, category: l.product.category, quantity: l.quantity, offer_id: l.pinned ? l.offer!.id : null })), own ? b.id : null);
    router.push("/builder");
  };
  return (
    <>
      <div className="mb-6 flex flex-wrap items-end justify-between gap-4"><div><h1 className="text-3xl font-bold tracking-tight">{b.title}</h1><p className="mt-1 text-sm text-muted">Сохранена {ago(b.updated_at)}. Цены показаны на сейчас.</p></div>
        <Button variant="primary" onClick={open}>{own ? "Изменить" : "Открыть в конфигураторе"}</Button></div>
      <div className="grid items-start gap-8 lg:grid-cols-[minmax(0,1fr)_22rem]">
        <Panel><ul className="divide-y divide-line px-4 sm:px-6">{b.evaluation.lines.map((l) => (
          <li key={l.product.id} className="flex gap-4 py-4"><ProductImage product={l.product} className="size-14" />
            <div className="min-w-0 flex-1 sm:flex sm:justify-between sm:gap-6"><div><p className="text-sm text-muted">{categoryOne[l.product.category]}{l.quantity > 1 && `, ${l.quantity} шт.`}</p><Link href={`/product/${l.product.slug}`} className="font-medium hover:text-link">{l.product.name}</Link></div>
              <div className="shrink-0 sm:text-right">{l.line_total_kgs && l.offer ? <><p className="font-semibold tabular-nums">{kgs(l.line_total_kgs)}</p><p className="text-sm text-muted">{l.offer.store_name}</p></> : <p className="text-sm text-warn">Актуальной цены нет</p>}</div></div></li>))}</ul></Panel>
        <aside className="space-y-5"><Panel className="bench p-5"><CaseView chosen={b.evaluation.lines.map((l) => l.product.category)} liquid={b.evaluation.lines.some((l) => l.product.specs.some((s) => s.key === "cooler_type" && s.value === "liquid"))} onPick={() => undefined} className="mx-auto w-full max-w-sm" /></Panel><Panel className="p-5"><Totals evaluation={b.evaluation} />
          {diff !== 0 && <p className="mt-3 text-sm text-muted">При сохранении было {kgs(b.saved_total_kgs)}: сейчас {diff > 0 ? "дороже" : "дешевле"} на {kgs(Math.abs(diff))}.</p>}</Panel>
          <Panel className="p-5"><h2 className="mb-3 text-lg font-semibold">Совместимость</h2><CompatibilityReport report={b.evaluation.compatibility} /></Panel></aside>
      </div>
      <div className="mt-6"><Order evaluation={b.evaluation} /></div>
    </>
  );
}
