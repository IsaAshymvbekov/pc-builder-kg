"use client";
import Link from "next/link";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useEffect, useState } from "react";
import { ChevronDown } from "lucide-react";
import { PRICE_NOTE, SCOPE_NOTE, SCREEN_NOTE } from "@/components/builder/summary";
import { ProductImage } from "@/components/products/product-image";
import { Button, cx, ErrorNotice, Notice, Panel, Skeleton, STATUS_COLOR, StatusIcon } from "@/components/ui";
import { api } from "@/lib/api";
import { count } from "@/lib/count";
import { kgs } from "@/lib/format";
import type { AutoBuild as Result, AutoPlan, Store } from "@/lib/types";
import { categoryOne, conditionLabel, verdictTitle } from "@/locales/ru";
import { useOpenPlan } from "./open-plan";

const PURPOSES = [["gaming", "Игры", "Одиночные и сетевые"], ["competitive", "Киберспорт", "CS2, Valorant, Dota 2"], ["office", "Офис и учёба", "Документы, браузер, видео"],
  ["programming", "Разработка", "Код, виртуальные машины"], ["workstation", "Монтаж и 3D", "Видео, рендер, графика"], ["ai", "Нейросети", "Локальные модели"]] as const;
const QUICK = [60_000, 90_000, 130_000, 200_000];
const field = (v: FormDataEntryValue | null) => String(v ?? "");

function Plan({ plan, budget }: { plan: AutoPlan; budget: number }) {
  const openPlan = useOpenPlan(), open = () => openPlan(plan);
  const e = plan.evaluation, left = budget - Number(e.total_kgs);
  return (
    <Panel aria-label={plan.title} className="flex flex-col">
      <div className="bench rounded-t-panel p-5"><h2 className="text-xl font-semibold">{plan.title}</h2><p className="mt-1 text-sm text-muted lg:min-h-10">{plan.summary}</p>
        <p className="display mt-3 text-3xl font-semibold tabular-nums">{kgs(e.total_kgs)}</p>
        <p className="mt-0.5 text-sm text-muted">{left >= 0 ? `Останется ${kgs(left)}` : `На ${kgs(-left)} больше бюджета`}</p>
        <Button variant="primary" className="mt-4 w-full" onClick={open} aria-label={`Открыть в конфигураторе: ${plan.title}`}>Открыть в конфигураторе</Button></div>
      <ul className="flex-1 divide-y divide-line px-5">{e.lines.map((l) => (
        <li key={l.product.id}><details className="group py-3"><summary className="flex list-none items-center gap-3 [&::-webkit-details-marker]:hidden">
          <ProductImage product={l.product} className="size-11" />
          <span className="min-w-0 flex-1"><span className="block text-sm text-muted">{categoryOne[l.product.category]}{l.quantity > 1 && `, ${l.quantity}\u00a0шт.`}{l.offer && l.offer.condition !== "new" && <span className="text-warn">, {conditionLabel[l.offer.condition]?.toLowerCase()}</span>}</span><span className="line-clamp-2 text-sm font-medium">{l.product.name}</span></span>
          <span className="shrink-0 text-sm tabular-nums">{l.line_total_kgs && kgs(l.line_total_kgs)}</span><ChevronDown size={16} className="shrink-0 text-muted transition-transform group-open:rotate-180" aria-hidden /></summary>
          <div className="mt-2 pl-14 text-sm"><p>{plan.parts.find((p) => p.product_id === l.product.id)?.reason}</p><p className="mt-1 text-muted">{l.offer?.store_name}. <Link href={`/product/${l.product.slug}`} className="text-link">О товаре</Link></p></div></details></li>))}</ul>
      <div className="flex gap-2 border-t border-line p-5 text-sm"><StatusIcon status={e.compatibility.status} /><p><span className={STATUS_COLOR[e.compatibility.status]}>{verdictTitle[e.compatibility.status]}</span>
        {e.compatibility.status !== "compatible" && <span className="text-muted">. {e.compatibility.findings.find((f) => f.status === e.compatibility.status && f.severity !== "info")?.explanation}</span>}</p></div>
    </Panel>
  );
}

export function AutoBuild() {
  const params = useSearchParams(), router = useRouter(), path = usePathname();
  const budget = Number(params.get("budget")) || 0, asked = budget >= 5000 && budget <= 5_000_000;
  const [draft, setDraft] = useState(params.get("budget") ?? ""), [purpose, setPurpose] = useState(params.get("purpose") ?? "gaming"), [screen, setScreen] = useState(params.get("monitor") === "1");
  const body = { budget_kgs: budget, purpose: params.get("purpose") ?? "gaming", resolution: params.get("resolution") ?? "1080p", cpu_brand: params.get("cpu") || null,
    gpu_brand: params.get("gpu") || null, store_slug: params.get("store") || null, upgradable: params.get("upgrade") === "1", used: params.get("used") === "1", monitor: params.get("monitor") === "1", refresh_rate: (params.get("monitor") === "1" && Number(params.get("hz"))) || null };
  const { data, error, refetch, isPlaceholderData } = useQuery({ queryKey: ["auto", body], queryFn: () => api<Result>("/auto-build/generate", { body }), enabled: asked, placeholderData: keepPreviousData, staleTime: 120_000, retry: false });
  useEffect(() => { if (asked) count("auto"); }, [asked]);
  const stores = useQuery({ queryKey: ["stores"], queryFn: () => api<Store[]>("/stores"), staleTime: 300_000 }).data?.filter((s) => s.status === "active") ?? [];
  const choice = (name: string, label: string, options: [string, string][]) =>
    <label className="block text-sm"><span className="mb-1.5 block text-muted">{label}</span><select name={name} defaultValue={params.get(name) ?? options[0]![0]} key={`${name}${options.length}`} className="field">{options.map(([v, t]) => <option key={v} value={v}>{t}</option>)}</select></label>;
  const plans = data?.plans ?? [];
  return (
    <>
      <h1 className="text-3xl font-semibold tracking-tight sm:text-4xl">Подбор ПК по бюджету</h1>
      <p className="mt-2 max-w-prose text-muted">Назовите сумму и задачу. Мы соберём совместимый компьютер из того, что сейчас есть в магазинах, и объясним выбор каждой детали.</p>
      <Panel className="mt-6 p-5 sm:p-7">
        <form onSubmit={(e) => { e.preventDefault(); const f = new FormData(e.currentTarget), p = new URLSearchParams();
          for (const k of ["budget", "purpose", "resolution", "cpu", "gpu", "store", "upgrade", "used", "monitor", "hz"]) if (field(f.get(k))) p.set(k, field(f.get(k)));
          router.replace(`${path}?${p}`, { scroll: false }); }}>
          <label htmlFor="budget" className="font-medium">Бюджет</label>
          <div className="mt-2 flex flex-wrap items-center gap-2">
            <div className="relative w-full sm:w-64"><input id="budget" name="budget" type="number" inputMode="numeric" min={5000} max={5_000_000} required value={draft} onChange={(e) => setDraft(e.target.value)} placeholder="100000" className="field h-12 pr-14 text-lg" /><span className="pointer-events-none absolute right-4 top-3 text-muted">сом</span></div>
            {QUICK.map((q) => <Button key={q} className="px-3" aria-pressed={draft === String(q)} onClick={() => setDraft(String(q))}>{q.toLocaleString("ru-RU")}</Button>)}
          </div>
          <p className="mt-2 text-sm text-muted">{screen ? "На системный блок вместе с монитором." : "Только на системный блок."}</p>
          <label className="mt-1 flex min-h-10 w-fit items-center gap-2.5 text-sm"><input type="checkbox" name="monitor" value="1" checked={screen} onChange={(e) => setScreen(e.target.checked)} className="size-4 accent-accent" />Нужен и монитор</label>
          <fieldset className="mt-6"><legend className="font-medium">Для чего</legend>
            <div className="mt-2 grid grid-cols-2 gap-2 lg:grid-cols-6">{PURPOSES.map(([v, title, hint]) => (
              <label key={v} className={cx("cursor-pointer rounded-control border p-3 has-[:focus-visible]:outline-2 has-[:focus-visible]:outline-link", purpose === v ? "border-glow bg-accent/20" : "border-line hover:border-muted")}>
                <input type="radio" name="purpose" value={v} checked={purpose === v} onChange={() => setPurpose(v)} className="sr-only" /><span className="block font-medium">{title}</span><span className={cx("mt-0.5 block text-sm", purpose !== v && "text-muted")}>{hint}</span></label>))}</div></fieldset>
          <div className="mt-6 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            {(screen || ["gaming", "competitive"].includes(purpose)) && choice("resolution", screen ? "Чёткость монитора" : "Чёткость вашего монитора", [["1080p", "Full HD, обычная"], ["1440p", "2K, чётче"], ["4k", "4K, самая чёткая"]])}
            {screen && choice("hz", "Плавность монитора", [["", "Подберите сами"], ["100", "от 100 Гц, учёба и работа"], ["144", "от 144 Гц, игры"], ["180", "от 180 Гц, быстрые игры"], ["240", "от 240 Гц, киберспорт"]])}
            {choice("cpu", "Процессор", [["", "Любой"], ["AMD", "AMD"], ["Intel", "Intel"]])}
            {purpose !== "office" && choice("gpu", "Видеокарта", [["", "Любая"], ["NVIDIA", "NVIDIA"], ["AMD", "AMD"], ["Intel", "Intel"]])}
            {choice("store", "Где покупать", [["", "Где дешевле"], ...stores.map((s): [string, string] => [s.slug, `Всё в ${s.name}`])])}
          </div>
          <div className="mt-6 flex flex-wrap items-center justify-between gap-4">
            <div className="flex flex-wrap gap-x-6"><label className="flex min-h-10 items-center gap-2.5 text-sm"><input type="checkbox" name="used" value="1" defaultChecked={params.get("used") === "1"} className="size-4 accent-accent" />Можно б/у, если дешевле</label>
            <label className="flex min-h-10 items-center gap-2.5 text-sm"><input type="checkbox" name="upgrade" value="1" defaultChecked={params.get("upgrade") === "1"} className="size-4 accent-accent" />Хочу потом менять процессор на новый</label></div>
            <Button type="submit" variant="primary" className="min-h-12 w-full px-8 text-base sm:w-auto">Подобрать</Button></div>
        </form>
      </Panel>
      <div className="mt-8" aria-live="polite">
        {error ? <ErrorNotice error={error} retry={() => refetch()} /> : asked && !data ? <div className="grid gap-5 lg:grid-cols-3">{[1, 2, 3].map((i) => <Skeleton key={i} className="h-[32rem]" />)}</div> : data && (
          <div className={isPlaceholderData ? "opacity-60" : ""}>
            {data.problem && <Notice title={data.problem}>{data.advice.map((a) => <p key={a} className="mt-1">{a}</p>)}</Notice>}
            {!data.problem && data.advice.map((a) => <p key={a} className="mb-5 rounded-control bg-raised px-4 py-3 text-sm">{a}</p>)}
            {data.closest && <div className="mt-5 max-w-md"><Plan plan={data.closest} budget={budget} /></div>}
            {plans.length > 0 && <><p className="mb-4 text-sm">{plans.some((p) => p.evaluation.lines.some((l) => l.product.category === "monitor")) ? SCREEN_NOTE : SCOPE_NOTE}</p><div className={cx("grid items-start gap-5", plans.length > 1 && "lg:grid-cols-3")}>{plans.map((p) => <Plan key={p.style} plan={p} budget={budget} />)}</div>
              <p className="mt-6 max-w-prose text-sm text-muted">{PRICE_NOTE} Скорость деталей мы сравниваем приблизительно, это не результаты тестов.</p></>}
          </div>)}
      </div>
    </>
  );
}
