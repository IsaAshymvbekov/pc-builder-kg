"use client";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { Search } from "lucide-react";
import { cx } from "@/components/ui";
import { useHydrated, useMeta } from "@/lib/hooks";
import { useBuild } from "@/stores/build";

const NAV = [["/builder", "Конфигуратор"], ["/catalog", "Каталог"], ["/compare", "Сравнение"], ["/builds", "Сборки"]] as const;

export function Header() {
  const path = usePathname(), router = useRouter(), hydrated = useHydrated();
  const parts = useBuild((s) => s.items.length), compare = useBuild((s) => s.compare.length);
  const count: Record<string, number> = hydrated ? { "/builder": parts, "/compare": compare } : {};
  const demo = useMeta().data?.demo_mode;
  return (
    <>
      {demo && <p className="bg-warn px-4 py-2 text-center text-sm font-medium text-black">Демо-режим: магазины, цены и товары вымышлены</p>}
      <header className="sticky top-0 z-30 border-b border-line bg-canvas">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center gap-x-6 px-4 sm:px-6">
          <Link href="/" className="py-4 text-lg font-bold tracking-tight">PC Builder KG</Link>
          <form role="search" className="relative ml-auto w-40 min-w-0 flex-1 sm:max-w-xs lg:order-3" onSubmit={(e) => {
            e.preventDefault();
            const q = String(new FormData(e.currentTarget).get("q") ?? "").trim();
            if (q) router.push(`/catalog?q=${encodeURIComponent(q)}`);
          }}>
            <Search size={16} className="pointer-events-none absolute left-3 top-3 text-muted" aria-hidden />
            <input name="q" type="search" aria-label="Поиск по каталогу" placeholder="Модель или артикул" className="field pl-9" />
          </form>
          <nav aria-label="Основная" className="-mx-4 flex w-screen overflow-x-auto px-2 sm:-mx-6 sm:px-4 lg:mx-0 lg:w-auto lg:px-0">
            {NAV.map(([href, label]) => {
              const active = path.startsWith(href);
              return <Link key={href} href={href} aria-current={active ? "page" : undefined}
                className={cx("whitespace-nowrap border-b-2 px-2 py-3 text-sm font-medium sm:px-3 lg:py-5", active ? "border-link" : "border-transparent text-muted hover:text-ink")}>
                {label}{!!count[href] && <span className="ml-1.5 tabular-nums text-link">{count[href]}</span>}</Link>;
            })}
          </nav>
        </div>
      </header>
    </>
  );
}
