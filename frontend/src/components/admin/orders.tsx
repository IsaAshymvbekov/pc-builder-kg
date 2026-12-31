"use client";
import { useState } from "react";
import { Button, cx } from "@/components/ui";
import { api } from "@/lib/api";
import { kgs } from "@/lib/format";
import { Load, Problem, useAction } from "./shared";

interface AOrder { id: string; code: string; store_name: string; channel: string; status: string; status_at: string; created_at: string; computers: number; company: boolean; lines: { name: string; quantity: number; price_kgs: string; url: string | null }[]; total_kgs: string; paid_kgs: string | null; commission_percent: string; commission_kgs: string; note: string | null }
const STATUS: Record<string, string> = { sent: "Отправлен", received: "Получен", processing: "Обработан", paid: "Оплачен", cancelled: "Отменён", returned: "Возврат" };
const TONE: Record<string, string> = { paid: "text-ok", cancelled: "text-bad", returned: "text-bad", sent: "text-warn" };
const CHANNEL: Record<string, string> = { whatsapp: "через WhatsApp", cart: "в корзину магазина", copy: "список скопирован" };
const when = (iso: string) => new Date(iso).toLocaleString("ru-RU", { day: "numeric", month: "long", hour: "2-digit", minute: "2-digit", timeZone: "Asia/Bishkek" });

function OrderRow({ o, admin }: { o: AOrder; admin: boolean }) {
  const [status, setStatus] = useState(o.status);
  const save = useAction((body: Record<string, unknown>) => api(`/admin/orders/${o.id}`, { method: "PATCH", body }));
  return (
    <li className="border-b border-line py-5 last:border-0">
      <div className="flex flex-wrap items-start justify-between gap-x-6 gap-y-1">
        <div><h3 className="font-semibold tabular-nums">{o.code} <span className={cx("ml-2 text-sm font-medium", TONE[o.status] ?? "text-link")}>{STATUS[o.status]}</span></h3>
          <p className="text-sm text-muted">{o.store_name}, {CHANNEL[o.channel]}, {when(o.created_at)}{o.computers > 1 && `, компьютеров: ${o.computers}`}{o.company && ", для компании"}</p></div>
        <div className="sm:text-right"><p className="font-semibold tabular-nums">{kgs(o.paid_kgs && o.status === "paid" ? o.paid_kgs : o.total_kgs)}</p>
          <p className="text-sm text-muted">{o.status === "paid" ? `комиссия ${Number(o.commission_percent)}%: ${kgs(o.commission_kgs)}` : "примерно"}</p></div>
      </div>
      <details className="mt-2 text-sm"><summary className="text-link">Состав, позиций: {o.lines.length}</summary>
        <ul className="mt-2 space-y-1">{o.lines.map((l, i) => <li key={i} className="flex justify-between gap-4"><span>{l.url ? <a href={l.url} target="_blank" rel="noopener noreferrer" className="hover:text-link">{l.name}</a> : l.name}{l.quantity > 1 && `, ${l.quantity} шт.`}</span><span className="shrink-0 tabular-nums text-muted">{kgs(Number(l.price_kgs) * l.quantity)}</span></li>)}</ul></details>
      {admin ? <form className="mt-3 flex flex-wrap items-end gap-3 text-sm" onSubmit={(e) => { e.preventDefault(); const f = new FormData(e.currentTarget);
        save.mutate({ status, paid_kgs: status === "paid" ? String(f.get("paid")).replace(/\s/g, "").replace(",", ".") : null, note: f.get("note") }); }}>
        <label><span className="mb-1 block text-muted">Статус</span><select value={status} onChange={(e) => setStatus(e.target.value)} className="field w-auto">{Object.entries(STATUS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></label>
        {status === "paid" && <label><span className="mb-1 block text-muted">Сколько оплатил покупатель, сом</span><input name="paid" required inputMode="decimal" defaultValue={Number(o.paid_kgs ?? o.total_kgs)} className="field w-44" /></label>}
        <label className="min-w-48 flex-1"><span className="mb-1 block text-muted">Заметка</span><input name="note" maxLength={500} defaultValue={o.note ?? ""} className="field" /></label>
        <Button type="submit" disabled={save.isPending}>Сохранить</Button>
      </form> : o.note && <p className="mt-2 text-sm">{o.note}</p>}
      <Problem error={save.error} />
    </li>
  );
}

export function Orders({ admin }: { admin: boolean }) {
  const [status, setStatus] = useState(""), [q, setQ] = useState(""), [page, setPage] = useState(1);
  const params = new URLSearchParams({ page: String(page), ...(status && { status }), ...(/\d/.test(q) && { q }) });
  return (
    <>
      <p className="max-w-prose pt-4 text-sm text-muted">«Отправлен» значит, что покупатель нажал кнопку. Купил ли он, знает магазин: спросите его и отметьте статус. Комиссия считается только с оплаченных.</p>
      <div className="mt-4 flex flex-wrap gap-3">
        <select value={status} onChange={(e) => { setStatus(e.target.value); setPage(1); }} aria-label="Статус заказа" className="field w-auto"><option value="">Все статусы</option>{Object.entries(STATUS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select>
        <input value={q} onChange={(e) => { setQ(e.target.value); setPage(1); }} placeholder="Номер заказа" aria-label="Номер заказа" className="field w-44" />
        {admin && <a href="/api/v1/admin/orders.csv" download className="inline-flex min-h-10 items-center text-sm text-link">Скачать таблицу</a>}
      </div>
      <Load<{ items: AOrder[]; total: number }> path={`/orders?${params}`}>{(d) => <>
        {!d.total && <p className="py-6 text-muted">{status || q ? "Таких заказов нет." : "Заказов пока нет. Они появятся, когда покупатель отправит сборку в магазин."}</p>}
        <ul className="mt-2">{d.items.map((o) => <OrderRow key={o.id + o.status + o.paid_kgs} o={o} admin={admin} />)}</ul>
        {d.total > 30 && <div className="mt-4 flex gap-3"><Button disabled={page === 1} onClick={() => setPage(page - 1)}>Назад</Button><Button disabled={page * 30 >= d.total} onClick={() => setPage(page + 1)}>Вперёд</Button></div>}</>}</Load>
    </>
  );
}
