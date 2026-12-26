"use client";
import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { api } from "@/lib/api";
import { kgs } from "@/lib/format";
import type { HistorySeries } from "@/lib/types";
import { cx, Skeleton } from "@/components/ui";

const COLORS = ["#338ced", "#e76624", "#00a888", "#d28e05"]; // validated for colour blindness on the panel surface
const day = (t: number) => new Date(t).toLocaleDateString("ru-RU", { day: "numeric", month: "short" });

/** Prices hold until they change, so the line is stepped and runs to today. */
export function toRows(series: HistorySeries[], now: number, from: number) {
  const times = [...new Set([from, now, ...series.flatMap((s) => s.points.map((p) => Date.parse(p.at)))])]
    .filter((t) => t >= from && t <= now).sort((a, b) => a - b);
  return times.map((t) => ({ t, ...Object.fromEntries(series.map((s) => {
    const last = s.points.filter((p) => Date.parse(p.at) <= t).at(-1);
    return [s.offer_id, last ? Number(last.price_kgs) : null];
  })) }));
}

export function PriceHistory({ slug }: { slug: string }) {
  const [days, setDays] = useState(90);
  const { data, error } = useQuery({ queryKey: ["history", slug, days], queryFn: async () => ({
    series: await api<HistorySeries[]>(`/products/${slug}/price-history?days=${days}`), now: Date.now() }) });
  if (error) return <p className="text-sm text-muted">{error.message}</p>;
  if (!data) return <Skeleton className="h-64" />;
  const series = data.series.slice(0, COLORS.length);
  const rows = toRows(series, data.now, data.now - days * 864e5);
  if (!series.some((s) => s.points.length > 1)) return <p className="text-muted">Цена ещё не менялась с тех пор, как мы за ней следим.</p>;
  return (
    <div>
      <div className="mb-4 flex flex-wrap items-center gap-x-5 gap-y-2">
        <ul className="mr-auto flex flex-wrap gap-x-5 gap-y-1 text-sm">{series.map((s, i) => <li key={s.offer_id} className="flex items-center gap-2"><span className="h-0.5 w-4" style={{ background: COLORS[i] }} />{s.store_name}</li>)}</ul>
        <div role="group" aria-label="Период" className="flex">{[30, 90, 365].map((d) => <button key={d} type="button" aria-pressed={d === days} onClick={() => setDays(d)}
          className={cx("min-h-8 rounded-control px-3 text-sm", d === days ? "bg-raised" : "text-muted hover:text-ink")}>{d === 365 ? "Год" : `${d} дней`}</button>)}</div>
      </div>
      <div className="h-64"><ResponsiveContainer width="100%" height="100%">
        <LineChart data={rows} margin={{ top: 4, right: 8, left: 0, bottom: 0 }}>
          <CartesianGrid vertical={false} stroke="#343a46" />
          <XAxis dataKey="t" type="number" scale="time" domain={["dataMin", "dataMax"]} tickFormatter={day} tick={{ fill: "#a3abba", fontSize: 12 }} tickLine={false} axisLine={false} minTickGap={48} />
          <YAxis domain={["auto", "auto"]} tickFormatter={(v: number) => v.toLocaleString("ru-RU")} tick={{ fill: "#a3abba", fontSize: 12 }} tickLine={false} axisLine={false} width={64} />
          <Tooltip cursor={{ stroke: "#a3abba" }} contentStyle={{ background: "#262a33", border: "1px solid #343a46", borderRadius: 8, fontSize: 14 }}
            itemStyle={{ color: "#f1f3f7" }} labelFormatter={(t) => day(Number(t))} formatter={(v) => kgs(Number(v))} />
          {series.map((s, i) => <Line key={s.offer_id} name={s.store_name} dataKey={s.offer_id} type="stepAfter" stroke={COLORS[i]} strokeWidth={2} dot={false} activeDot={{ r: 4 }} isAnimationActive={false} />)}
        </LineChart>
      </ResponsiveContainer></div>
      <details className="mt-3 text-sm"><summary className="text-link">Показать таблицей</summary>
        <table className="mt-3 w-full max-w-md"><thead><tr className="text-left text-muted"><th className="py-1 font-normal">Дата</th><th className="font-normal">Магазин</th><th className="text-right font-normal">Цена</th></tr></thead>
          <tbody>{series.flatMap((s) => s.points.map((p) => ({ ...p, s: s.store_name }))).sort((a, b) => b.at.localeCompare(a.at)).map((p, i) =>
            <tr key={i} className="border-t border-line"><td className="py-1.5">{day(Date.parse(p.at))}</td><td>{p.s}</td><td className="text-right tabular-nums">{kgs(p.price_kgs)}</td></tr>)}</tbody></table></details>
      {data.series.length > series.length && <p className="mt-2 text-sm text-muted">На графике {series.length} самых выгодных предложения из {data.series.length}.</p>}
    </div>
  );
}
