"use client";
import { useState } from "react";
import { kgs } from "@/lib/format";
import { Load } from "./shared";

interface Day { day: string; visits: number; orders: number }
interface Stats { visits: number; started: number; auto: number; builds_saved: number; orders: number; orders_kgs: string; paid: number; paid_kgs: string; commission_kgs: string; days: Day[];
  stores: { store_name: string; orders: number; paid: number; paid_kgs: string; commission_kgs: string }[]; viewed: { name: string; count: number }[]; ordered: { name: string; count: number }[] }
const date = (iso: string) => new Date(`${iso}T00:00:00Z`).toLocaleDateString("ru-RU", { day: "numeric", month: "long", timeZone: "UTC" });

/** One measure, one chart: visits and orders differ a hundredfold and must not share an axis. */
function Days({ title, days, field }: { title: string; days: Day[]; field: "visits" | "orders" }) {
  const [at, setAt] = useState<number | null>(null);
  const top = Math.max(1, ...days.map((d) => d[field])), shown = at === null ? null : days[at];
  return (
    <figure className="min-w-0">
      <figcaption className="flex justify-between gap-4 text-sm"><span className="font-medium">{title}</span><span className="tabular-nums text-muted" aria-live="polite">{shown ? `${date(shown.day)}: ${shown[field]}` : `больше всего за день: ${Math.max(...days.map((d) => d[field]))}`}</span></figcaption>
      <div role="img" aria-label={`${title} по дням, всего ${days.reduce((n, d) => n + d[field], 0)}`} className="mt-3 flex h-28 items-end border-b border-line" onPointerLeave={() => setAt(null)}>{days.map((d, i) => (
        <div key={d.day} className="flex h-full flex-1 items-end justify-center px-px" onPointerEnter={() => setAt(i)} onClick={() => setAt(i)}>
          <div className={`w-full max-w-6 rounded-t-[4px] ${at === i ? "bg-glow" : "bg-accent"}`} style={{ height: d[field] ? `max(3px, ${(d[field] / top) * 100}%)` : 0 }} /></div>))}</div>
      <div className="mt-1.5 flex justify-between text-sm text-muted"><span>{date(days[0]!.day)}</span><span>{date(days.at(-1)!.day)}</span></div>
    </figure>
  );
}

const List = ({ title, rows, empty }: { title: string; rows: { name: string; count: number }[]; empty: string }) => (
  <section className="min-w-0"><h3 className="font-semibold">{title}</h3>{rows.length ? <ol className="mt-2 divide-y divide-line text-sm">{rows.map((r) => <li key={r.name} className="flex justify-between gap-4 py-2"><span className="min-w-0">{r.name}</span><span className="tabular-nums text-muted">{r.count}</span></li>)}</ol> : <p className="mt-2 text-sm text-muted">{empty}</p>}</section>);

export function Statistics() {
  const [days, setDays] = useState(30);
  return (
    <>
      <div className="flex flex-wrap items-center justify-between gap-3 pt-4"><p className="max-w-prose text-sm text-muted">Без личных данных: сайт считает количество, а не людей. Один браузер за день это одно посещение. Браузер, где вы входили в кабинет, не учитывается.</p>
        <select value={days} onChange={(e) => setDays(Number(e.target.value))} aria-label="За какой срок" className="field w-auto"><option value={7}>7 дней</option><option value={30}>30 дней</option><option value={90}>90 дней</option></select></div>
      <Load<Stats> path={`/stats?days=${days}`}>{(s) => <>
        <dl className="mt-6 grid grid-cols-2 gap-x-8 gap-y-5 sm:grid-cols-4">{([
          ["Посещения", s.visits], ["Начали сборку", s.started], ["Отправили заказ", s.orders], ["Оплачено заказов", s.paid],
          ["Подбор по бюджету", s.auto], ["Сумма заказов, примерно", kgs(s.orders_kgs)], ["Продажи", kgs(s.paid_kgs)], ["Комиссия", kgs(s.commission_kgs)]] as const)
          .map(([k, v]) => <div key={k}><dt className="text-sm text-muted">{k}</dt><dd className="mt-0.5 text-xl font-semibold tabular-nums">{v}</dd></div>)}</dl>
        <div className="mt-8 grid gap-8 lg:grid-cols-2"><Days title="Посещения" days={s.days} field="visits" /><Days title="Заказы" days={s.days} field="orders" /></div>
        {s.stores.length > 0 && <div className="mt-8 overflow-x-auto"><table className="w-full min-w-[34rem] text-sm"><thead><tr className="border-b border-line text-left text-muted">{["Магазин", "Заказов", "Оплачено", "Продажи", "Комиссия"].map((h, i) => <th key={h} scope="col" className={`py-2 font-medium ${i ? "pl-4 text-right" : ""}`}>{h}</th>)}</tr></thead>
          <tbody>{s.stores.map((r) => <tr key={r.store_name} className="border-b border-line last:border-0"><th scope="row" className="py-2.5 text-left font-medium">{r.store_name}</th>{[r.orders, r.paid, kgs(r.paid_kgs), kgs(r.commission_kgs)].map((v, i) => <td key={i} className="py-2.5 pl-4 text-right tabular-nums">{v}</td>)}</tr>)}</tbody></table></div>}
        <div className="mt-8 grid gap-8 lg:grid-cols-2"><List title="Чаще смотрят" rows={s.viewed} empty="Пока никто не открывал карточки." /><List title="Чаще заказывают" rows={s.ordered} empty="Заказов пока нет." /></div>
      </>}</Load>
    </>
  );
}
