"use client";
import { ShoppingCart } from "lucide-react";
import { useState } from "react";
import { knownCode, openWhenReady, orderCode } from "@/lib/orders";
import { ago, kgs, plural } from "@/lib/format";
import type { Evaluation } from "@/lib/types";

/** People read a total as "everything on the desk". */
export const SCOPE_NOTE = "Это цена системного блока. Монитор, клавиатура, мышь и Windows в сумму не входят.";
export const SCREEN_NOTE = "Монитор уже в цене. Клавиатура, мышь и Windows в сумму не входят.";
export const PRICE_NOTE = "Цена примерная. Окончательную называет магазин, она может отличаться от нашей.";

/** Straight to the shop that can take the build into its cart. */
export function Checkout({ evaluation: e }: { evaluation: Evaluation }) {
  const [, refresh] = useState(0);
  const shop = e.store_totals.find((s) => s.cart_url), all = e.lines.length;
  if (!shop) return <a href="#order" className="flex min-h-12 items-center justify-center rounded-control bg-accent text-sm font-medium text-white hover:bg-accent-hover">Перейти к заказу</a>;
  const request = { store_slug: shop.store_slug, computers: 1, company: false,
    items: e.lines.filter((l) => shop.offers[l.product.id]).map((l) => ({ product_id: l.product.id, quantity: l.quantity, offer_id: shop.offers[l.product.id]! })) };
  const code = knownCode(request);
  return (
    <div className="space-y-2">
      <a href={shop.cart_url!} target="_blank" rel="noopener noreferrer" onClick={(x) => {
        if (code) return;
        x.preventDefault();
        void openWhenReady(orderCode(request, "cart").then(() => { refresh((v) => v + 1); return shop.cart_url!; }));
      }} className="flex min-h-12 items-center justify-center gap-2 rounded-control bg-accent px-4 text-sm font-medium text-white hover:bg-accent-hover"><ShoppingCart size={17} aria-hidden />Оформить на {shop.store_name}</a>
      {code && <p role="status" className="text-sm">Номер заказа <strong className="tabular-nums">{code}</strong>, назовите его менеджеру.</p>}
      <p className="text-sm text-muted">{shop.covered === all ? `Вся сборка попадёт в корзину магазина, примерно ${kgs(shop.total_kgs)}.` : `В корзину попадёт ${shop.covered} из ${all} ${plural(all, "детали", "деталей", "деталей")}, примерно ${kgs(shop.total_kgs)}. Остального у магазина нет.`} <a href="#order" className="text-link">Другие способы и заказ для компании</a></p>
    </div>
  );
}

export function Totals({ evaluation: e }: { evaluation: Evaluation }) {
  const priced = e.lines.length - e.unpriced;
  const checked = e.lines.flatMap((l) => l.offer?.last_checked_at ?? []).sort()[0];
  return (
    <div>
      <p className="text-sm text-muted">Примерная стоимость</p>
      <p className="display text-4xl font-semibold tabular-nums tracking-tight">{kgs(e.total_kgs)}</p>
      <p className="mt-2 text-sm">{e.lines.some((l) => l.product.category === "monitor") ? SCREEN_NOTE : SCOPE_NOTE}</p>
      {checked && <p className="mt-2 text-sm text-muted">{PRICE_NOTE} Цены проверены {ago(checked)}.</p>}
      {e.unpriced > 0 && <p className="mt-1 text-sm text-warn">Без {e.unpriced} {plural(e.unpriced, "детали", "деталей", "деталей")}: нет актуальной цены</p>}
      {e.store_totals.length > 1 && <div className="mt-4 border-t border-line pt-4 text-sm"><p className="font-medium">Если покупать в одном магазине</p>
        <ul className="mt-2 space-y-1.5">{e.store_totals.slice(0, 4).map((s) => <li key={s.store_name} className="flex justify-between gap-4"><span className="text-muted">{s.store_name}{s.covered < priced && `, ${s.covered} из ${priced}`}</span><span className="tabular-nums">{kgs(s.total_kgs)}</span></li>)}</ul></div>}
    </div>
  );
}
