"use client";
import Link from "next/link";
import { useMutation, useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Check, Copy, Minus, Plus, Replace, Trash2 } from "lucide-react";
import { CategoryIcon } from "@/components/products/category-icon";
import { OffersTable } from "@/components/products/offers-table";
import { ProductImage } from "@/components/products/product-image";
import { Button, cx, ErrorNotice, LinkButton, Panel, Skeleton, StatusIcon } from "@/components/ui";
import { api } from "@/lib/api";
import { ago, keySpecs, kgs, shortSpec } from "@/lib/format";
import { useEvaluation } from "@/lib/hooks";
import { pickHref } from "@/lib/suggest";
import type { BuildLine, Evaluation, Offer, Status } from "@/lib/types";
import { categoryOne, verdictTitle } from "@/locales/ru";
import { MULTIPLE, useBuild } from "@/stores/build";

import { useRouter } from "next/navigation";
import { CaseView } from "./case-view";
import { CompatibilityReport } from "./compatibility";
import { Order } from "./order";
import { Checkout, Totals } from "./summary";

const SLOTS = ["cpu", "motherboard", "ram", "gpu", "ssd", "hdd", "psu", "case", "cooler", "fan", "monitor"];
const OPTIONAL: Record<string, string> = { gpu: "Не нужна, если графика есть в процессоре", hdd: "Не нужен, если хватает SSD. Берут для фото, видео и архивов", cooler: "Не нужен, если есть в комплекте", fan: "Сначала выберите корпус: часто они уже стоят в нём", monitor: "Если экрана ещё нет. Его цена прибавится к сборке" };
const RANK: Status[] = ["compatible", "warning", "unknown", "incompatible"];

function Offers({ line }: { line: BuildLine }) {
  const setOffer = useBuild((s) => s.setOffer);
  const { data, error } = useQuery({ queryKey: ["offers", line.product.id], queryFn: () => api<Offer[]>(`/products/${line.product.id}/offers`) });
  if (error) return <p className="py-3 text-sm text-muted">{error.message}</p>;
  if (!data) return <Skeleton className="my-3 h-16" />;
  return <>{line.pinned && <button type="button" className="pt-3 text-sm text-link" onClick={() => setOffer(line.product.id, null)}>Всегда брать самую низкую цену</button>}
    <OffersTable offers={data} chosen={line.pinned ? line.offer?.id : null} onChoose={(o) => setOffer(line.product.id, o.id)} /></>;
}

function Line({ line, all, worst }: { line: BuildLine; all: BuildLine[]; worst?: Status }) {
  const { remove, setQuantity } = useBuild();
  const [open, setOpen] = useState(false);
  const { product: p, offer } = line, many = MULTIPLE.includes(p.category);
  return (
    <div className="py-4">
      <div className="flex gap-4">
        <ProductImage product={p} className="size-14 sm:size-16" />
        <div className="min-w-0 flex-1">
          <div className="flex flex-col gap-x-6 gap-y-2 sm:flex-row sm:justify-between">
            <div className="min-w-0">
              <p className="flex items-start gap-2"><Link href={`/product/${p.slug}`} className="font-semibold hover:text-link">{p.name}</Link>{worst && worst !== "compatible" && <span className="mt-0.5"><StatusIcon status={worst} /></span>}</p>
              <p className="mt-1 text-sm text-muted">{keySpecs(p.category, p.specs).filter((s) => typeof s.value !== "boolean").map(shortSpec).join(", ")}</p>
            </div>
            <div className="shrink-0 sm:text-right">
              {line.line_total_kgs && offer ? <><p className="text-lg font-semibold tabular-nums">{kgs(line.line_total_kgs)}</p><p className="text-sm text-muted">{offer.store_name}, {ago(offer.last_checked_at)}</p></>
                : <p className="text-sm text-warn">Актуальной цены нет</p>}
            </div>
          </div>
          {line.pin_lost && <p className="mt-2 text-sm text-warn">Выбранное вами предложение больше не действует. Показана самая низкая цена.</p>}
        </div>
      </div>
      <div className="mt-2 flex flex-wrap items-center gap-1 sm:pl-20">
        {many && <div className="mr-2 flex items-center rounded-control border border-line" role="group" aria-label={`Количество: ${p.name}`}>
          <button type="button" className="grid size-9 place-items-center disabled:opacity-40" disabled={line.quantity <= 1} onClick={() => setQuantity(p.id, line.quantity - 1)} aria-label="Меньше"><Minus size={14} /></button>
          <span className="w-6 text-center text-sm tabular-nums">{line.quantity}</span>
          <button type="button" className="grid size-9 place-items-center disabled:opacity-40" disabled={line.quantity >= 16} onClick={() => setQuantity(p.id, line.quantity + 1)} aria-label="Больше"><Plus size={14} /></button></div>}
        {p.offers_total > 0 && <Button variant="ghost" className="px-2.5" aria-expanded={open} onClick={() => setOpen(!open)}>Все цены ({p.offers_total})</Button>}
        <LinkButton variant="ghost" className="px-2.5" href={pickHref(p.category, all, p.id)}><Replace size={15} aria-hidden />Заменить</LinkButton>
        <Button variant="ghost" className="px-2.5" onClick={() => remove(p.id)} aria-label={`Убрать ${p.name}`}><Trash2 size={15} aria-hidden />Убрать</Button>
      </div>
      {open && <div className="mt-2 border-t border-line sm:ml-20"><Offers line={line} /></div>}
    </div>
  );
}

function Save({ evaluation }: { evaluation: Evaluation }) {
  const { items, editing, mine, remember } = useBuild();
  const current = mine.find((m) => m.id === editing);
  const [title, setTitle] = useState(current?.title ?? "Моя сборка"), [copied, setCopied] = useState(false);
  const save = useMutation({
    mutationFn: async (_saved: typeof items) => {
      const body = { title: title.trim() || "Моя сборка", items: items.map(({ product_id, quantity, offer_id }) => ({ product_id, quantity, offer_id })) };
      if (current) await api(`/builds/${current.id}`, { method: "PUT", body, headers: { "X-Edit-Token": current.edit_token } });
      const made = current ?? await api<{ id: string; share_token: string; edit_token: string }>("/builds", { body });
      return { id: made.id, share_token: made.share_token, edit_token: made.edit_token, title: body.title, saved_at: new Date().toISOString() };
    },
    onSuccess: remember,
  });
  const share = save.data?.share_token ?? current?.share_token;
  const link = share && typeof window !== "undefined" ? `${location.origin}/b/${share}` : null;
  const saved = save.isSuccess && save.variables === items; // any later edit makes it unsaved again
  return (
    <form className="space-y-3 border-t border-line pt-5" onSubmit={(e) => { e.preventDefault(); save.mutate(items); }}>
      <label className="block text-sm"><span className="mb-1.5 block text-muted">Название сборки</span><input className="field" value={title} maxLength={120} onChange={(e) => setTitle(e.target.value)} /></label>
      <Button type="submit" className="w-full" disabled={save.isPending || !evaluation.lines.length}>{save.isPending ? "Сохраняем…" : current ? "Сохранить изменения" : "Сохранить и получить ссылку"}</Button>
      {save.error && <p role="alert" className="text-sm text-bad">{save.error.message}</p>}
      {link && <div className="text-sm">{saved && <p role="status" className="mb-2 flex items-center gap-2 text-ok"><Check size={16} aria-hidden />Сохранено</p>}
        <div className="flex gap-2"><input readOnly value={link} aria-label="Ссылка на сборку" className="field" onFocus={(e) => e.target.select()} />
          <Button aria-label="Скопировать ссылку" className="px-3" onClick={() => void navigator.clipboard?.writeText(link).then(() => setCopied(true), () => undefined)}>{copied ? <Check size={16} /> : <Copy size={16} />}</Button></div></div>}
    </form>
  );
}

const Side = ({ e }: { e: Evaluation }) => <>
  <Panel className="space-y-5 p-5"><Totals evaluation={e} /><Checkout evaluation={e} /><Save evaluation={e} /></Panel>
  <Panel id="compatibility" className="scroll-mt-24 p-5"><h2 className="mb-3 text-lg font-semibold">Совместимость</h2><CompatibilityReport report={e.compatibility} /></Panel>
</>;

export function Builder() {
  const { evaluation: e, error, refetch, items, hydrated, isPlaceholderData } = useEvaluation();
  const { clear, editing, mine, setOffers } = useBuild(), router = useRouter();
  if (!hydrated || (items.length > 0 && !e && !error)) return <Skeleton className="h-[36rem]" />;
  const lines = e?.lines ?? [];
  const worst: Record<string, Status> = {};
  for (const f of e?.compatibility.findings ?? []) if (f.severity !== "info") for (const id of f.affected)
    if (RANK.indexOf(f.status) > RANK.indexOf(worst[id] ?? "compatible")) worst[id] = f.status;
  const status = e?.compatibility.findings.length ? e.compatibility.status : null;
  const air = e?.compatibility.findings.find((f) => f.rule === "case_airflow");
  const hint = (c: string) => c === "fan" && air ? [air.explanation, air.suggestion].filter(Boolean).join(" ") : OPTIONAL[c];
  const current = mine.find((m) => m.id === editing);
  const pick = (c: string) => {
    if (lines.some((l) => l.product.category === c)) document.getElementById(`slot-${c}`)?.scrollIntoView({ block: "center" });
    else router.push(pickHref(c, lines));
  };
  const picture = <CaseView chosen={lines.map((l) => l.product.category)} onPick={pick}
    bad={lines.filter((l) => worst[l.product.id] === "incompatible").map((l) => l.product.category)}
    liquid={lines.some((l) => l.product.specs.some((s) => s.key === "cooler_type" && s.value === "liquid"))} className="mx-auto w-full max-w-sm" />;
  return (
    <>
      <div className="mb-6 flex flex-wrap items-end justify-between gap-4">
        <div><h1 className="text-3xl font-bold tracking-tight">{current ? current.title : "Конфигуратор"}</h1>
          {!items.length && <p className="mt-2 text-muted">Начните с любой детали. Дальше мы сузим выбор до того, что к ней подходит. Или <Link href="/auto-build" className="text-link">назовите бюджет</Link>, и мы соберём за вас.</p>}</div>
        {items.length > 0 && <Button variant="ghost" onClick={() => { if (confirm("Убрать все детали из сборки?")) clear(); }}>Начать заново</Button>}
      </div>
      {error && <div className="mb-6"><ErrorNotice error={error} retry={() => refetch()} /></div>}
      <div className="grid items-start gap-6 lg:grid-cols-[minmax(0,1fr)_25rem] lg:grid-rows-[auto_1fr]">
        <Panel className="bench p-5 lg:col-start-2 lg:row-start-1">{picture}</Panel>
        <Panel aria-label="Детали" className={cx("divide-y divide-line px-4 sm:px-6 lg:col-start-1 lg:row-span-2 lg:row-start-1", isPlaceholderData && "opacity-70")}>
          {SLOTS.map((c) => {
            const mineLines = lines.filter((l) => l.product.category === c), full = mineLines.length > 0 && !MULTIPLE.includes(c);
            return (
              <div key={c} id={`slot-${c}`} className="py-1">
                <div className="flex min-h-14 items-center gap-3">
                  <span className={mineLines.length ? "text-link" : "text-muted"}><CategoryIcon category={c} size={20} /></span>
                  <div className="flex-1"><h2 className="font-medium">{categoryOne[c]}</h2>{(!mineLines.length || (c === "fan" && air?.status === "warning")) && hint(c) && <p className={cx("text-sm", c === "fan" && air?.status === "warning" ? "text-warn" : "text-muted")}>{hint(c)}</p>}</div>
                  {!full && <LinkButton href={pickHref(c, lines)} aria-label={`${mineLines.length ? "Добавить ещё" : "Выбрать"}: ${categoryOne[c]}`}>{mineLines.length ? "Ещё" : "Выбрать"}</LinkButton>}
                </div>
                {mineLines.map((l) => <Line key={l.product.id} line={l} all={lines} worst={worst[l.product.id]} />)}
              </div>
            );
          })}
        </Panel>
        {e && <aside aria-label="Итог сборки" className="space-y-5 lg:sticky lg:top-24 lg:col-start-2"><Side e={e} /></aside>}
      </div>
      {e && <div className="mt-6"><Order evaluation={e} onOneStore={setOffers} /></div>}
      {e && <div className="sticky bottom-0 z-20 -mx-4 mt-6 flex items-center justify-between gap-4 border-t border-line bg-panel px-4 py-3 sm:-mx-6 sm:px-6 lg:hidden">
        <p className="text-xl font-bold tabular-nums">{kgs(e.total_kgs)}</p>
        {status && <button type="button" onClick={() => document.getElementById("compatibility")?.scrollIntoView()} className="flex min-h-10 items-center gap-2 text-right text-sm"><StatusIcon status={status} />{verdictTitle[status]}</button>}
      </div>}
    </>
  );
}
