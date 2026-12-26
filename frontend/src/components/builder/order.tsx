"use client";
import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Check, Copy, ExternalLink, MessageCircle, ShoppingCart } from "lucide-react";
import { Button, cx, Panel } from "@/components/ui";
import { api } from "@/lib/api";
import { kgs, plural } from "@/lib/format";
import { orderText, splitByStore, whatsappLink, type StoreOrder } from "@/lib/order";
import type { Evaluation, Store } from "@/lib/types";

const action = (main: boolean) => cx("inline-flex min-h-11 flex-1 items-center justify-center gap-2 whitespace-nowrap rounded-control px-4 text-sm font-medium",
  main ? "bg-accent text-white hover:bg-accent-hover" : "border border-muted/40 hover:border-muted");

function StoreCard({ order, store, cart }: { order: StoreOrder; store?: Store; cart?: string }) {
  const [copied, setCopied] = useState(false);
  const text = orderText(order);
  return (
    <li className="flex flex-col rounded-panel bg-raised p-5">
      <div className="flex items-baseline justify-between gap-4"><h3 className="text-lg font-semibold">{order.name}</h3><p className="display text-xl font-semibold tabular-nums">{kgs(order.total)}</p></div>
      <ul className="mt-3 flex-1 space-y-2 text-sm">{order.lines.map((l) => (
        <li key={l.product.id} className="flex justify-between gap-4">
          {l.offer!.product_url ? <a href={l.offer!.product_url} target="_blank" rel="noopener noreferrer nofollow" className="inline-flex items-start gap-1.5 hover:text-link">{l.product.name}<ExternalLink size={13} className="mt-1 shrink-0 text-muted" aria-hidden /></a> : <span>{l.product.name}</span>}
          <span className="shrink-0 tabular-nums text-muted">{l.quantity > 1 && `${l.quantity} шт. `}{kgs(l.line_total_kgs!)}</span></li>))}</ul>
      <div className="mt-5 flex flex-wrap gap-2">
        {cart && <a href={cart} target="_blank" rel="noopener noreferrer" className={action(true)}><ShoppingCart size={17} aria-hidden />Положить в корзину {order.name}</a>}
        {store?.whatsapp && !store.is_demo && <a href={whatsappLink(store.whatsapp, text)} target="_blank" rel="noopener noreferrer"
          className={action(!cart)}><MessageCircle size={17} aria-hidden />Отправить в WhatsApp</a>}
        <Button className="min-h-11 border-muted/40" onClick={() => void navigator.clipboard?.writeText(text).then(() => setCopied(true), () => undefined)}>{copied ? <Check size={16} aria-hidden /> : <Copy size={16} aria-hidden />}{copied ? "Скопировано" : "Скопировать заказ"}</Button>
      </div>
      {cart && <p className="mt-3 text-sm text-muted">Откроется корзина магазина с этими товарами. Нажмите один раз: повторное нажатие добавит их ещё раз.</p>}
      {store?.is_demo && <p className="mt-3 text-sm text-muted">Демо-магазину писать некуда. У настоящего магазина здесь будет кнопка WhatsApp.</p>}
    </li>
  );
}

export function Order({ evaluation: e, onOneStore }: { evaluation: Evaluation; onOneStore?: (offers: Record<string, string> | null) => void }) {
  const { data: stores } = useQuery({ queryKey: ["stores"], queryFn: () => api<Store[]>("/stores"), staleTime: 300_000 });
  const orders = splitByStore(e.lines), priced = e.lines.length - e.unpriced;
  if (!orders.length) return null;
  const single = orders.length === 1 ? orders[0]!.slug : null;
  const cheapest = orders.every((o) => o.lines.every((l) => !l.pinned));
  const full = e.store_totals.filter((s) => s.covered === priced);
  const choice = (active: boolean, label: string, price: string | null, onClick: () => void) => (
    <button key={label} type="button" aria-pressed={active} onClick={onClick} className={cx("min-h-11 rounded-control border px-4 py-2 text-left text-sm", active ? "border-glow bg-accent/20" : "border-line hover:border-muted")}>{label}{price && <span className="ml-2 tabular-nums text-muted">{kgs(price)}</span>}</button>);
  return (
    <Panel id="order" className="p-5 sm:p-7">
      <h2 className="text-2xl font-semibold tracking-tight">Заказать</h2>
      <p className="mt-1.5 max-w-prose text-muted">{orders.length === 1 ? "Все детали из одного магазина. Передайте ему готовый список: менеджер подтвердит наличие и цену." : `Детали из ${orders.length} ${plural(orders.length, "магазина", "магазинов", "магазинов")}. Каждому уйдёт свой список.`}</p>
      {onOneStore && full.length > 0 && <div role="group" aria-label="Где покупать" className="mt-5 flex flex-wrap gap-2">
        {choice(cheapest, "Где дешевле", null, () => onOneStore(null))}
        {full.map((s) => choice(!cheapest && single === s.store_slug, `В одном магазине: ${s.store_name}`, s.total_kgs, () => onOneStore(s.offers)))}</div>}
      <ul className="mt-5 grid items-stretch gap-4 lg:grid-cols-2">{orders.map((o) => <StoreCard key={o.slug} order={o} cart={e.carts[o.slug]} store={stores?.find((s) => s.slug === o.slug)} />)}</ul>
    </Panel>
  );
}
