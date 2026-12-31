"use client";
import { useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import { CaseView } from "@/components/builder/case-view";
import { PartArt } from "@/components/products/part-art";
import { TopBuilds, TopParts } from "@/components/home/showcase";
import { Button, LinkButton, Notice, Skeleton } from "@/components/ui";
import { api } from "@/lib/api";
import { plural } from "@/lib/format";
import { useAssembly } from "@/components/home/use-assembly";
import { useEvaluation, useMeta } from "@/lib/hooks";
import { pickHref } from "@/lib/suggest";
import type { Showcase } from "@/lib/types";
import { categoryOne } from "@/locales/ru";

const START = ["cpu", "motherboard", "ram", "gpu", "ssd", "psu", "case", "cooler"];

/** What people come for goes first. */
const ORDER = ["gpu", "cpu", "motherboard", "ram", "ssd", "psu", "cooler", "case", "monitor", "fan", "hdd", "peripheral"];
const place = (c: string) => (ORDER.indexOf(c) + 1 || 99);

/** Before the first choice the picture shows where all this is heading. */
const SHOWCASE = [...START, "fan", "hdd"];

export default function Home() {
  const { evaluation } = useEvaluation(), router = useRouter();
  const meta = useMeta().data;
  const lines = evaluation?.lines ?? [];
  const href = (c: string) => (lines.some((l) => l.product.category === c) ? "/builder" : pickHref(c, lines));
  const show = useQuery({ queryKey: ["showcase"], queryFn: () => api<Showcase>("/auto-build/showcase"), staleTime: 300_000 });
  const { ref: rig, shown, done } = useAssembly(lines.length ? lines.map((l) => l.product.category) : SHOWCASE), [hot, setHot] = useState<string | null>(null);
  const total = meta?.categories.reduce((n, c) => n + c.count, 0);
  return (
    <div className="space-y-16">
      <section className="bench relative isolate overflow-hidden rounded-panel border border-line">
        <div className="room-light pointer-events-none absolute inset-0 -z-10 hidden lg:block" data-on={done} aria-hidden />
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
          <div ref={rig}><CaseView chosen={shown} power={done ? "on" : "off"} hot={hot} onHot={setHot} onPick={(c) => router.push(href(c))} className="mx-auto w-full max-w-md" /></div>
        </div>
        <ul className="mt-6 grid grid-cols-2 gap-px border-t border-line bg-line sm:grid-cols-4 lg:mt-2">
          {START.map((c) => {
            const line = lines.find((l) => l.product.category === c);
            return (
              <li key={c} className={hot === c ? "bg-raised shadow-[inset_0_0_0_2px_var(--color-glow)]" : "bg-panel"} onPointerEnter={() => setHot(c)} onPointerLeave={() => setHot(null)} onFocus={() => setHot(c)} onBlur={() => setHot(null)}><Link href={href(c)} className="flex h-full flex-col gap-3 px-4 py-4 sm:flex-row sm:items-center hover:bg-raised">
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

      {total !== 0 && (show.isLoading ? <Skeleton className="h-[30rem]" /> : show.data && <>
        <TopBuilds builds={show.data.builds} />
        <TopParts title="Топовые видеокарты" href="/catalog/gpu" all="Все видеокарты" products={show.data.gpus} />
        <TopParts title="Топовые процессоры" href="/catalog/cpu" all="Все процессоры" products={show.data.cpus} />
      </>)}

      {!!total && (
        <section>
          <h2 className="text-2xl font-semibold tracking-tight">Каталог</h2>
          <ul className="mt-5 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            {[...meta!.categories].filter((c) => c.count).sort((a, b) => place(a.slug) - place(b.slug)).map((c) => (
              <li key={c.slug}><Link href={`/catalog/${c.slug}`} className="flex items-center gap-4 rounded-panel bg-panel p-4 hover:bg-raised"><PartArt category={c.slug} className="size-14 shrink-0" />
                <span><span className="font-medium">{c.name}</span><span className="block text-sm text-muted">{c.count} {plural(c.count, "товар", "товара", "товаров")}</span></span></Link></li>
            ))}
          </ul>
        </section>
      )}
    </div>
  );
}
