"use client";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { useState, type MouseEvent } from "react";
import { Check, Copy, ExternalLink, MessageCircle, ShoppingCart } from "lucide-react";
import { Button, cx, Panel } from "@/components/ui";
import { api } from "@/lib/api";
import { kgs, plural } from "@/lib/format";
import { itemsOf, knownCode, openWhenReady, orderCode, type Channel } from "@/lib/orders";
import { orderText, splitByStore, whatsappLink, type OrderOptions, type StoreOrder } from "@/lib/order";
import type { Evaluation, Store } from "@/lib/types";
import { PRICE_NOTE } from "./summary";

const action = (main: boolean) => cx("inline-flex min-h-11 flex-1 items-center justify-center gap-2 whitespace-nowrap rounded-control px-4 text-sm font-medium",
  main ? "bg-accent text-white hover:bg-accent-hover" : "border border-muted/40 hover:border-muted");

function StoreCard({ order, store, cart, options }: { order: StoreOrder; store?: Store; cart?: string; options: OrderOptions }) {
  const [copied, setCopied] = useState(false), [, refresh] = useState(0);
  const request = { store_slug: order.slug, computers: options.computers, company: options.company, items: itemsOf(order.lines) };
  const code = knownCode(request), n = options.computers;
  const text = (number: string | null) => orderText(order, { ...options, code: number });
  /** First press asks for a number, then opens the shop. Later presses are ordinary links. */
  const go = (channel: Channel, url: (number: string | null) => string) => (x: MouseEvent) => {
    if (code) return;
    x.preventDefault();
    void openWhenReady(orderCode(request, channel).then((number) => { refresh((v) => v + 1); return url(number); }));
  };
  const copy = async () => {
    const ready = orderCode(request, "copy").then(text);
    try {
      // Safari lets a page copy later only what was promised during the press.
      if (typeof ClipboardItem !== "undefined") await navigator.clipboard.write([new ClipboardItem({ "text/plain": ready.then((t) => new Blob([t], { type: "text/plain" })) })]);
      else await navigator.clipboard.writeText(await ready);
      setCopied(true);
    } catch { /* the browser refused: the button keeps its old label */ }
    await ready; // a refusal comes before the number does
    refresh((v) => v + 1);
  };
  const bargain = (options.company || n > 1) && !!store?.whatsapp && !store.is_demo; // a discount is agreed with a person, not in a cart
  return (
    <li className="flex flex-col rounded-panel bg-raised p-5">
      <div className="flex items-baseline justify-between gap-4"><h3 className="text-lg font-semibold">{order.name}</h3><div className="text-right"><p className="display text-xl font-semibold tabular-nums">{kgs(order.total * n)}</p>{n > 1 && <p className="text-sm text-muted">{n} × {kgs(order.total)}</p>}</div></div>
      <ul className="mt-3 flex-1 space-y-2 text-sm">{order.lines.map((l) => (
        <li key={l.product.id} className="flex justify-between gap-4">
          {l.offer!.product_url ? <a href={l.offer!.product_url} target="_blank" rel="noopener noreferrer nofollow" className="inline-flex items-start gap-1.5 hover:text-link">{l.product.name}<ExternalLink size={13} className="mt-1 shrink-0 text-muted" aria-hidden /></a> : <span>{l.product.name}</span>}
          <span className="shrink-0 tabular-nums text-muted">{l.quantity > 1 && `${l.quantity} шт. `}{kgs(l.line_total_kgs!)}</span></li>))}</ul>
      <div className="mt-5 flex flex-wrap gap-2">
        {cart && <a href={cart} target="_blank" rel="noopener noreferrer" onClick={go("cart", () => cart)} className={action(!bargain)}><ShoppingCart size={17} aria-hidden />Положить в корзину {order.name}</a>}
        {store?.whatsapp && !store.is_demo && <a href={whatsappLink(store.whatsapp, text(code))} target="_blank" rel="noopener noreferrer" onClick={go("whatsapp", (number) => whatsappLink(store.whatsapp!, text(number)))}
          className={cx(action(bargain || !cart), bargain && "order-first")}><MessageCircle size={17} aria-hidden />{bargain ? "Запросить цену в WhatsApp" : "Отправить в WhatsApp"}</a>}
        <Button className="min-h-11 border-muted/40" onClick={() => void copy()}>{copied ? <Check size={16} aria-hidden /> : <Copy size={16} aria-hidden />}{copied ? "Скопировано" : "Скопировать заказ"}</Button>
      </div>
      {code && <p role="status" className="mt-3 text-sm">Номер заказа <strong className="tabular-nums">{code}</strong>. {cart ? "В корзину магазина он не передаётся, назовите его менеджеру." : "Назовите его, если магазин спросит, откуда вы."}</p>}
      {cart && <p className="mt-3 text-sm text-muted">Откроется корзина магазина с этими товарами. Нажмите один раз: повторное нажатие добавит их ещё раз.</p>}
      {store?.is_demo && <p className="mt-3 text-sm text-muted">Демо-магазину писать некуда. У настоящего магазина здесь будет кнопка WhatsApp.</p>}
    </li>
  );
}

export function Order({ evaluation: e, onOneStore }: { evaluation: Evaluation; onOneStore?: (offers: Record<string, string> | null) => void }) {
  const { data: stores } = useQuery({ queryKey: ["stores"], queryFn: () => api<Store[]>("/stores"), staleTime: 300_000 });
  const [computers, setComputers] = useState(1), [company, setCompany] = useState(false);
  const carts = useQuery({ queryKey: ["carts", e.lines.map((l) => [l.product.id, l.quantity, l.offer?.id]), computers], enabled: computers > 1, placeholderData: keepPreviousData,
    queryFn: () => api<Evaluation>("/builds/evaluate", { body: { computers, items: e.lines.map((l) => ({ product_id: l.product.id, quantity: l.quantity, offer_id: l.offer?.id ?? null })) } }).then((r) => r.carts) });
  const links = computers === 1 ? e.carts : carts.isPlaceholderData ? {} : carts.data ?? {}; // never a cart with the wrong quantity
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
      <p className="mt-1.5 max-w-prose text-muted">{orders.length === 1 ? "Все детали из одного магазина. Передайте ему готовый список." : `Детали из ${orders.length} ${plural(orders.length, "магазина", "магазинов", "магазинов")}. Каждому уйдёт свой список.`} {PRICE_NOTE}</p>
      <div className="mt-5 flex flex-wrap items-center gap-x-8 gap-y-3 text-sm">
        <label className="flex items-center gap-3">Сколько таких компьютеров<input type="number" min={1} max={500} value={computers} onChange={(x) => setComputers(Math.min(500, Math.max(1, Math.floor(Number(x.target.value)) || 1)))} className="field w-20" /></label>
        <label className="flex min-h-10 items-center gap-2.5"><input type="checkbox" className="size-4 accent-accent" checked={company} onChange={(x) => setCompany(x.target.checked)} />Покупаю для компании</label>
      </div>
      {(company || computers > 1) && <p className="mt-3 max-w-prose text-sm">Компаниям и на партию магазин может дать цену ниже, на сайте её не видно. Запросите её у менеджера: в сообщении уже будет весь список.</p>}
      {onOneStore && full.length > 0 && <div role="group" aria-label="Где покупать" className="mt-5 flex flex-wrap gap-2">
        {choice(cheapest, "Где дешевле", null, () => onOneStore(null))}
        {full.map((s) => choice(!cheapest && single === s.store_slug, `В одном магазине: ${s.store_name}`, s.total_kgs, () => onOneStore(s.offers)))}</div>}
      <ul className="mt-5 grid items-stretch gap-4 lg:grid-cols-2">{orders.map((o) => <StoreCard key={o.slug} order={o} options={{ computers, company }} cart={links[o.slug]} store={stores?.find((s) => s.slug === o.slug)} />)}</ul>
    </Panel>
  );
}
