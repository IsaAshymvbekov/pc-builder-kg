"use client";
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { Button, cx, ErrorNotice, Notice, Panel, Skeleton } from "@/components/ui";
import { api, ApiError } from "@/lib/api";
import { markStaff } from "@/lib/count";
import { ago, kgs } from "@/lib/format";
import type { Product, ProductPage } from "@/lib/types";
import { Orders } from "./orders";
import { Statistics } from "./statistics";
import { Load, Problem, useAction } from "./shared";
import { availabilityLabel, categoryOne, freshnessLabel } from "@/locales/ru";

interface Dash { products: number; offers: number; active_stores: number; fresh: number; aging: number; stale: number; needs_review: number; errors_7d: number; last_sync_at: string | null }
interface AStore { id: string; slug: string; name: string; status: string; status_note: string | null; whatsapp: string | null; commission_percent: string; integration_type: string; integration_config: Record<string, unknown>; sync_interval_minutes: number; fresh_hours: number; stale_hours: number; last_sync_at: string | null }
interface Run { id: string; store_name: string; source: string; started_at: string; status: string; products_found: number; products_created: number; offers_created: number; offers_updated: number; sent_to_review: number; errors_count: number; note: string | null }
interface Review { offer_id: string; store_name: string; raw_title: string; category: string | null; brand: string | null; model: string | null; mpn: string | null; price_kgs: string; product_url: string | null; reason: string | null; candidates: { product_id: string; name: string; slug: string; score: string; reason: string }[] }
interface AOffer { id: string; product_name: string | null; product_slug: string | null; raw_title: string; store_name: string; price_kgs: string; availability: string; freshness: "fresh" | "aging" | "stale" | "unknown"; last_checked_at: string | null; is_hidden: boolean; match_status: string }

const STORE_STATUS: Record<string, string> = { active: "Работает", pending_verification: "Ждёт разрешения", disabled: "Отключён", error: "Ошибка источника" };
const RUN_STATUS: Record<string, string> = { running: "Идёт", success: "Успешно", partial: "С ошибками", failed: "Не удалось" };

function Login() {
  const login = useAction((f: FormData) => api("/auth/login", { body: { email: f.get("email"), password: f.get("password") } }));
  return (
    <form className="mx-auto max-w-sm space-y-4 py-10" onSubmit={(e) => { e.preventDefault(); login.mutate(new FormData(e.currentTarget)); }}>
      <h1 className="text-2xl font-bold">Вход для редакторов</h1>
      <label className="block text-sm"><span className="mb-1.5 block text-muted">Почта</span><input name="email" type="email" autoComplete="username" required className="field" /></label>
      <label className="block text-sm"><span className="mb-1.5 block text-muted">Пароль</span><input name="password" type="password" autoComplete="current-password" required className="field" /></label>
      <Button type="submit" variant="primary" className="w-full" disabled={login.isPending}>Войти</Button><Problem error={login.error} />
    </form>
  );
}

function StoreCard({ s, admin }: { s: AStore; admin: boolean }) {
  const patch = useAction((body: Record<string, unknown>) => api(`/admin/stores/${s.id}`, { method: "PATCH", body }));
  const sync = useAction(() => api(`/admin/stores/${s.id}/sync`, { method: "POST" }));
  const upload = useAction((f: FormData) => api<Run>(`/admin/stores/${s.id}/import`, { body: f }));
  const done = upload.data as Run | undefined;
  return (
    <li className="space-y-4 border-b border-line py-6 last:border-0">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="max-w-prose"><h3 className="font-semibold">{s.name}</h3><p className="text-sm text-muted">{STORE_STATUS[s.status]}. {s.last_sync_at ? `Обновлён ${ago(s.last_sync_at)}` : "Ещё не обновлялся"}</p>{s.status_note && <p className="mt-1 text-sm text-warn">{s.status_note}</p>}</div>
        {admin && <div className="flex flex-wrap gap-2">
          {!["manual", "kivano", "itline"].includes(s.integration_type) && s.status !== "disabled" && <Button disabled={sync.isPending} onClick={() => sync.mutate()}>Обновить сейчас</Button>}
          {s.status === "active" ? <Button variant="ghost" onClick={() => patch.mutate({ status: "disabled" })}>Отключить</Button> : <Button variant="ghost" onClick={() => patch.mutate({ status: "active" })}>Включить</Button>}</div>}
      </div>
      {sync.isSuccess && <p role="status" className="text-sm text-ok">Обновление поставлено в очередь</p>}
      <Problem error={patch.error ?? sync.error} />
      <form className="flex flex-wrap items-center gap-3 text-sm" onSubmit={(e) => { e.preventDefault(); const f = new FormData(e.currentTarget); f.set("full_snapshot", f.has("full") ? "true" : "false"); f.delete("full"); upload.mutate(f); }}>
        <input type="file" name="file" required accept=".xlsx,.csv,.xml,.yml" aria-label={`Прайс-лист ${s.name}`} className="max-w-64 file:mr-3 file:min-h-9 file:rounded-control file:border-0 file:bg-raised file:px-3 file:text-ink" />
        <label className="flex items-center gap-2"><input type="checkbox" name="full" className="size-4 accent-accent" />Это весь ассортимент магазина</label>
        <Button type="submit" disabled={upload.isPending}>{upload.isPending ? "Загружаем…" : "Загрузить прайс-лист"}</Button>
      </form>
      {done && <p role="status" className="text-sm text-muted">{RUN_STATUS[done.status]}: найдено {done.products_found}, новых предложений {done.offers_created}, изменено {done.offers_updated}, на проверку {done.sent_to_review}, ошибок {done.errors_count}.</p>}
      <Problem error={upload.error} />
      {admin && <details className="text-sm"><summary className="text-link">Настройки источника</summary>
        <form className="mt-3 grid max-w-xl gap-3 sm:grid-cols-3" onSubmit={(e) => {
          e.preventDefault(); const f = new FormData(e.currentTarget), num = (k: string) => Number(f.get(k));
          let config: unknown; try { config = JSON.parse(String(f.get("config"))); } catch { return alert("Настройки: проверьте формат JSON"); }
          patch.mutate({ whatsapp: String(f.get("whatsapp")).replace(/\D/g, "") || null, commission_percent: String(f.get("commission")).replace(",", ".") || "0", integration_type: f.get("type"), integration_config: config, sync_interval_minutes: num("interval"), fresh_hours: num("fresh"), stale_hours: num("stale") });
        }}>
          <label className="sm:col-span-3"><span className="mb-1 block text-muted">Способ загрузки</span><select name="type" defaultValue={s.integration_type} className="field"><option value="manual">Файл вручную</option><option value="feed">Прайс-лист по ссылке</option>{!["manual", "feed"].includes(s.integration_type) && <option value={s.integration_type}>Адаптер {s.integration_type}</option>}</select></label>
          <label className="sm:col-span-3"><span className="mb-1 block text-muted">WhatsApp для заказов, с кодом страны</span><input name="whatsapp" inputMode="tel" defaultValue={s.whatsapp ?? ""} placeholder="996700123456" className="field" /></label>
          <label className="sm:col-span-3"><span className="mb-1 block text-muted">Комиссия с оплаченного заказа, %. Действует на новые заказы</span><input name="commission" inputMode="decimal" defaultValue={Number(s.commission_percent)} className="field" /></label>
          <label><span className="mb-1 block text-muted">Интервал, мин</span><input name="interval" type="number" min={15} defaultValue={s.sync_interval_minutes} className="field" /></label>
          <label><span className="mb-1 block text-muted">Свежая до, ч</span><input name="fresh" type="number" min={1} defaultValue={s.fresh_hours} className="field" /></label>
          <label><span className="mb-1 block text-muted">Устарела после, ч</span><input name="stale" type="number" min={2} defaultValue={s.stale_hours} className="field" /></label>
          <label className="sm:col-span-3"><span className="mb-1 block text-muted">Настройки прайс-листа (JSON: url, format, category_map, param_map)</span><textarea name="config" rows={4} defaultValue={JSON.stringify(s.integration_config, null, 2)} className="field h-auto py-2 font-mono" /></label>
          <Button type="submit" className="sm:col-span-3">Сохранить настройки</Button>
        </form></details>}
    </li>
  );
}

function Stores({ admin }: { admin: boolean }) {
  const create = useAction((f: FormData) => api("/admin/stores", { body: { name: f.get("name"), slug: f.get("slug") } }));
  return (
    <>
      <Load<AStore[]> path="/stores">{(d) => d.length ? <ul>{d.map((s) => <StoreCard key={s.id} s={s} admin={admin} />)}</ul> : <p className="py-6 text-muted">Магазинов пока нет.</p>}</Load>
      {admin && <form className="mt-6 flex flex-wrap items-end gap-3 border-t border-line pt-6 text-sm" onSubmit={(e) => { e.preventDefault(); create.mutate(new FormData(e.currentTarget)); }}>
        <label><span className="mb-1 block text-muted">Название магазина</span><input name="name" required className="field" /></label>
        <label><span className="mb-1 block text-muted">Код латиницей</span><input name="slug" required pattern="[a-z0-9\-]{2,80}" className="field" /></label>
        <Button type="submit">Добавить магазин</Button><Problem error={create.error} /></form>}
    </>
  );
}

function ReviewCard({ r }: { r: Review }) {
  const [creating, setCreating] = useState(false), [q, setQ] = useState("");
  const act = useAction((body: Record<string, unknown>) => api(`/admin/offers/${r.offer_id}/resolve`, { body }));
  const found = useQuery({ queryKey: ["admin-search", q], queryFn: () => api<ProductPage>(`/search?q=${encodeURIComponent(q)}`), enabled: q.trim().length > 1 });
  const option = (id: string, name: string, hint?: string) => <li key={id} className="flex items-center justify-between gap-4 py-2"><div><p>{name}</p>{hint && <p className="text-sm text-muted">{hint}</p>}</div><Button disabled={act.isPending} onClick={() => act.mutate({ action: "match", product_id: id })}>Тот же товар</Button></li>;
  return (
    <li className="space-y-3 border-b border-line py-6 last:border-0">
      <div className="flex justify-between gap-4"><div><h3 className="font-semibold">{r.raw_title}</h3><p className="text-sm text-muted">{r.store_name}{r.mpn && `, артикул ${r.mpn}`}{r.product_url && <>, <a href={r.product_url} target="_blank" rel="noopener noreferrer" className="text-link">страница товара</a></>}</p></div><p className="shrink-0 font-semibold tabular-nums">{kgs(r.price_kgs)}</p></div>
      {r.reason && <p className="text-sm text-warn">{r.reason}</p>}
      {r.candidates.length > 0 && <ul className="divide-y divide-line rounded-control bg-raised px-4">{r.candidates.map((c) => option(c.product_id, c.name, c.reason))}</ul>}
      <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Найти другой товар" aria-label="Найти другой товар" className="field max-w-sm" />
      {q && found.data && <ul className="divide-y divide-line">{found.data.items.map((p) => option(p.id, p.name))}</ul>}
      {creating ? <form className="grid gap-3 text-sm sm:grid-cols-4" onSubmit={(e) => { e.preventDefault(); act.mutate({ action: "create", ...Object.fromEntries([...new FormData(e.currentTarget)].filter(([, v]) => v)) }); }}>
        <select name="category" defaultValue={r.category ?? ""} required className="field" aria-label="Категория"><option value="">Категория</option>{Object.entries(categoryOne).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select>
        <input name="brand" defaultValue={r.brand ?? ""} placeholder="Бренд" aria-label="Бренд" required className="field" /><input name="model" defaultValue={r.model ?? ""} placeholder="Точная модель" aria-label="Модель" required className="field" /><input name="mpn" defaultValue={r.mpn ?? ""} placeholder="Артикул производителя" aria-label="Артикул" className="field" />
        <Button type="submit" variant="primary" disabled={act.isPending}>Создать товар</Button></form>
        : <div className="flex gap-2"><Button onClick={() => setCreating(true)}>Другой, создать новый</Button><Button variant="ghost" disabled={act.isPending} onClick={() => act.mutate({ action: "reject" })}>Не показывать</Button></div>}
      <Problem error={act.error} />
    </li>
  );
}

function Runs() {
  const [open, setOpen] = useState<string | null>(null);
  return <Load<Run[]> path="/parser-runs">{(d) => !d.length ? <p className="py-6 text-muted">Обновлений ещё не было.</p> : <ul>{d.map((r) => (
    <li key={r.id} className="border-b border-line py-4 text-sm last:border-0"><div className="flex flex-wrap justify-between gap-2"><p><span className="font-medium">{r.store_name}</span> <span className={r.status === "failed" ? "text-bad" : r.status === "partial" ? "text-warn" : "text-ok"}>{RUN_STATUS[r.status]}</span></p><p className="text-muted">{ago(r.started_at)}</p></div>
      <p className="mt-1 text-muted">Найдено {r.products_found}, новых {r.offers_created}, изменено {r.offers_updated}, на проверку {r.sent_to_review}, ошибок {r.errors_count}</p>{r.note && <p className="mt-1 text-warn">{r.note}</p>}
      {r.errors_count > 0 && <button type="button" className="mt-1 text-link" onClick={() => setOpen(open === r.id ? null : r.id)}>{open === r.id ? "Скрыть ошибки" : "Показать ошибки"}</button>}
      {open === r.id && <Load<{ id: string; message: string }[]> path={`/parser-errors?run_id=${r.id}`}>{(es) => <ul className="mt-2 space-y-1">{es.map((e) => <li key={e.id}>{e.message}</li>)}</ul>}</Load>}</li>))}</ul>}</Load>;
}

function Offers() {
  const [band, setBand] = useState("stale"), [page, setPage] = useState(1);
  const hide = useAction((o: AOffer) => api(`/admin/offers/${o.id}/hidden`, { method: "PUT", body: { hidden: !o.is_hidden } }));
  const unlink = useAction((o: AOffer) => api(`/admin/offers/${o.id}/resolve`, { body: { action: "unlink" } }));
  return (
    <>
      <select value={band} onChange={(e) => { setBand(e.target.value); setPage(1); }} aria-label="Какие предложения" className="field mt-4 w-auto"><option value="stale">Устаревшие</option><option value="aging">Скоро устареют</option><option value="fresh">Свежие</option><option value="hidden">Скрытые</option></select>
      <Problem error={hide.error ?? unlink.error} />
      <Load<{ items: AOffer[]; total: number }> path={`/offers?freshness=${band}&page=${page}`}>{(d) => <>{!d.total && <p className="py-6 text-muted">Таких предложений нет.</p>}<ul>{d.items.map((o) => (
        <li key={o.id} className="flex flex-wrap items-center justify-between gap-3 border-b border-line py-4 text-sm"><div className="min-w-0"><p className="font-medium">{o.product_slug ? <Link href={`/product/${o.product_slug}`} className="hover:text-link">{o.product_name}</Link> : o.raw_title}</p>
          <p className="text-muted">{o.store_name}: {kgs(o.price_kgs)}. {availabilityLabel[o.availability]}. {freshnessLabel[o.freshness]}, {ago(o.last_checked_at)}</p>{o.product_name !== o.raw_title && <p className="text-muted">В магазине: {o.raw_title}</p>}</div>
          <div className="flex gap-2">{o.match_status === "matched" && <Button variant="ghost" onClick={() => unlink.mutate(o)}>Не тот товар</Button>}<Button onClick={() => hide.mutate(o)}>{o.is_hidden ? "Показать" : "Скрыть"}</Button></div></li>))}</ul>
        {d.total > 30 && <div className="mt-4 flex gap-3"><Button disabled={page === 1} onClick={() => setPage(page - 1)}>Назад</Button><Button disabled={page * 30 >= d.total} onClick={() => setPage(page + 1)}>Вперёд</Button></div>}</>}</Load>
    </>
  );
}

interface Def { key: string; label: string; unit: string; kind: string; critical: boolean }
function Pick({ label, category, exclude, onPick }: { label: string; category: string; exclude?: string; onPick: (p: Product) => void }) {
  const [q, setQ] = useState("");
  const found = useQuery({ queryKey: ["admin-pick", category, q], queryFn: () => api<ProductPage>(`/products?category=${category}&page_size=8&q=${encodeURIComponent(q)}`), enabled: q.trim().length > 1 });
  return <div className="max-w-md"><input value={q} onChange={(e) => setQ(e.target.value)} aria-label={label} placeholder={label} className="field" />
    {q && <ul className="mt-2 divide-y divide-line">{found.data?.items.filter((x) => x.id !== exclude).map((x) => <li key={x.id}><button type="button" className="w-full py-2.5 text-left text-sm hover:text-link" onClick={() => { onPick(x); setQ(""); }}>{x.name}</button></li>)}</ul>}</div>;
}

function Merge({ product, onDone }: { product: Product; onDone: () => void }) {
  const [into, setInto] = useState<Product | null>(null);
  const merge = useAction(() => api(`/admin/products/${product.id}/merge`, { body: { into_product_id: into!.id } }).then(onDone));
  return (
    <section className="mt-8 border-t border-line pt-6"><h3 className="font-semibold">Это дубль другого товара</h3>
      <p className="mb-3 mt-1 max-w-prose text-sm text-muted">Предложения, история цен и сборки перейдут к выбранному товару. Старая ссылка будет вести на него. Отменить объединение нельзя.</p>
      <Pick label="Какой товар оставить" category={product.category} exclude={product.id} onPick={setInto} />
      {into && <div className="mt-3 rounded-control bg-raised p-4 text-sm"><p>«{product.name}» исчезнет из каталога, останется «{into.name}».</p>
        <div className="mt-3 flex gap-2"><Button variant="primary" disabled={merge.isPending} onClick={() => merge.mutate()}>Объединить</Button><Button variant="ghost" onClick={() => setInto(null)}>Отмена</Button></div></div>}
      <Problem error={merge.error} /></section>
  );
}

interface Support { cpu_id: string; cpu_name: string; supported: boolean; min_bios_version: string | null; source_url: string | null }
function CpuSupport({ board }: { board: Product }) {
  const [cpu, setCpu] = useState<Product | null>(null);
  const save = useAction((body: Record<string, unknown>) => api(`/admin/products/${board.id}/cpu-support`, { method: "PUT", body }).then(() => setCpu(null)));
  return (
    <section className="mt-8 border-t border-line pt-6"><h3 className="font-semibold">Какие процессоры поддерживает плата</h3>
      <p className="mb-3 mt-1 max-w-prose text-sm text-muted">Перенесите сюда строки из списка CPU Support на сайте производителя. Эти данные важнее общей таблицы чипсетов.</p>
      <Load<Support[]> path={`/products/${board.id}/cpu-support`}>{(d) => <ul className="mb-3 divide-y divide-line text-sm">{d.map((r) => <li key={r.cpu_id} className="flex justify-between gap-4 py-2"><span>{r.cpu_name}</span><span className={r.supported ? "text-ok" : "text-bad"}>{r.supported ? (r.min_bios_version ? `Нужен BIOS ${r.min_bios_version}` : "Поддерживается") : "Не поддерживается"}</span></li>)}</ul>}</Load>
      <Pick label="Найти процессор" category="cpu" onPick={setCpu} />
      {cpu && <form className="mt-3 grid max-w-xl gap-3 text-sm" onSubmit={(e) => { e.preventDefault(); const f = new FormData(e.currentTarget); save.mutate({ cpu_id: cpu.id, supported: f.get("supported") === "yes", min_bios_version: f.get("bios") || null, source_url: f.get("source") }); }}>
        <p className="font-medium">{cpu.name}</p>
        <select name="supported" aria-label="Поддержка" className="field"><option value="yes">Есть в списке поддержки</option><option value="no">Нет в списке поддержки</option></select>
        <input name="bios" aria-label="Минимальная версия BIOS" placeholder="Минимальная версия BIOS, если указана" className="field" />
        <input name="source" type="url" required aria-label="Страница производителя" placeholder="Ссылка на страницу производителя" className="field" />
        <Button type="submit" variant="primary" disabled={save.isPending}>Сохранить</Button></form>}
      <Problem error={save.error} /></section>
  );
}

function Specs({ admin }: { admin: boolean }) {
  const [q, setQ] = useState(""), [id, setId] = useState<string | null>(null);
  const found = useQuery({ queryKey: ["admin-search", q], queryFn: () => api<ProductPage>(`/search?q=${encodeURIComponent(q)}`), enabled: q.trim().length > 1 });
  const p = found.data?.items.find((x) => x.id === id);
  const save = useAction((body: Record<string, unknown>) => api(`/admin/products/${id}/specs`, { method: "PUT", body }));
  return (
    <div className="pt-4">
      <input value={q} onChange={(e) => { setQ(e.target.value); setId(null); save.reset(); }} placeholder="Название или артикул" aria-label="Найти товар" className="field max-w-md" />
      {!p && <ul className="mt-3 max-w-md divide-y divide-line">{found.data?.items.map((x) => <li key={x.id}><button type="button" className="w-full py-3 text-left hover:text-link" onClick={() => setId(x.id)}>{x.name}</button></li>)}</ul>}
      {p && <Load<Record<string, Def[]>> path="/spec-schema">{(schema) => { const value = (k: string) => { const v = p.specs.find((s) => s.key === k)?.value; return v === undefined ? "" : Array.isArray(v) ? v.join(", ") : typeof v === "boolean" ? (v ? "да" : "нет") : String(v); };
        return <form key={p.id} className="mt-5" onSubmit={(e) => { e.preventDefault(); const f = new FormData(e.currentTarget), specs: Record<string, string | null> = {};
          for (const d of schema[p.category] ?? []) { const v = String(f.get(d.key) ?? "").trim(); if (v !== value(d.key)) specs[d.key] = v || null; }
          const url = String(f.get("source_url")); save.mutate({ specs, source: url ? "manufacturer" : "manual", source_url: url || null }); }}>
          <h3 className="font-semibold">{p.name}</h3><p className="mt-1 text-sm text-muted">Пустое поле значит «нет данных». Выделенные поля нужны для проверки совместимости.</p>
          <div className="mt-4 grid gap-4 text-sm sm:grid-cols-2 lg:grid-cols-3">{(schema[p.category] ?? []).map((d) => <label key={d.key}><span className={cx("mb-1 block", d.critical ? "font-medium" : "text-muted")}>{d.label}{d.unit && `, ${d.unit}`}</span><input name={d.key} defaultValue={value(d.key)} placeholder={d.kind === "bool" ? "да или нет" : d.kind === "list" ? "через запятую" : ""} className="field" /></label>)}
            <label className="sm:col-span-2 lg:col-span-3"><span className="mb-1 block text-muted">Страница производителя, откуда взяты данные</span><input name="source_url" type="url" className="field" /></label></div>
          <Button type="submit" variant="primary" className="mt-4" disabled={save.isPending}>Сохранить характеристики</Button>{save.isSuccess && <span role="status" className="ml-3 text-sm text-ok">Сохранено</span>}<Problem error={save.error} /></form>; }}</Load>}
      {p?.category === "motherboard" && <CpuSupport key={`c${p.id}`} board={p} />}
      {p && admin && <Merge key={`m${p.id}`} product={p} onDone={() => setId(null)} />}
    </div>
  );
}

const TABS = [["orders", "Заказы"], ["stats", "Статистика"], ["stores", "Магазины"], ["review", "На проверку"], ["runs", "Обновления"], ["offers", "Предложения"], ["specs", "Товары"]] as const;

export function Admin() {
  const [tab, setTab] = useState<(typeof TABS)[number][0]>("orders");
  const me = useQuery({ queryKey: ["me"], queryFn: () => api<{ email: string; role: string }>("/auth/me"), retry: false });
  const logout = useAction(() => api("/auth/logout", { method: "POST" }));
  const allowed = ["admin", "editor"].includes(me.data?.role ?? "");
  useEffect(() => { if (allowed) markStaff(); }, [allowed]);
  if (me.isLoading) return <Skeleton className="h-96" />;
  if (me.error) return me.error instanceof ApiError && me.error.status === 401 ? <Login /> : <ErrorNotice error={me.error} retry={() => me.refetch()} />;
  if (!["admin", "editor"].includes(me.data!.role)) return <Notice title="Нет доступа">Этот раздел открыт только редакторам.</Notice>;
  return (
    <>
      <div className="flex flex-wrap items-center justify-between gap-3"><h1 className="text-3xl font-bold tracking-tight">Управление</h1><div className="flex items-center gap-2 text-sm text-muted">{me.data!.email}<Button variant="ghost" onClick={() => logout.mutate()}>Выйти</Button></div></div>
      <Load<Dash> path="/dashboard">{(d) => <dl className="mt-6 grid grid-cols-2 gap-x-8 gap-y-4 sm:grid-cols-4">{([["Товары", d.products], ["Предложения", d.offers], ["Свежие цены", d.fresh], ["Устаревшие цены", d.stale], ["Ждут проверки", d.needs_review], ["Активные магазины", d.active_stores], ["Ошибки за 7 дней", d.errors_7d], ["Последнее обновление", d.last_sync_at ? ago(d.last_sync_at) : "не было"]] as const).map(([k, v]) => <div key={k}><dt className="text-sm text-muted">{k}</dt><dd className="mt-0.5 font-semibold tabular-nums">{v}</dd></div>)}</dl>}</Load>
      <Panel className="mt-8 px-4 pb-6 sm:px-6"><div role="tablist" aria-label="Разделы" className="flex overflow-x-auto border-b border-line">{TABS.map(([k, l]) => <button key={k} role="tab" type="button" aria-selected={tab === k} onClick={() => setTab(k)} className={cx("whitespace-nowrap border-b-2 px-3 py-4 text-sm font-medium", tab === k ? "border-link" : "border-transparent text-muted hover:text-ink")}>{l}</button>)}</div>
        <div role="tabpanel">{tab === "orders" ? <Orders admin={me.data!.role === "admin"} /> : tab === "stats" ? <Statistics /> : tab === "stores" ? <Stores admin={me.data!.role === "admin"} /> : tab === "runs" ? <Runs /> : tab === "offers" ? <Offers /> : tab === "specs" ? <Specs admin={me.data!.role === "admin"} />
          : <Load<{ items: Review[]; total: number }> path="/products/review">{(d) => d.total ? <><p className="max-w-prose py-4 text-sm text-muted">Под каждым предложением магазина показано, на что оно похоже. Если это одно и то же до версии и цвета, нажмите «Тот же товар», и цены окажутся рядом. Если отличается объём, цвет или версия, нажмите «Другой, создать новый». Сомневаетесь, создайте новый: лишнюю карточку потом можно объединить, а чужая цена введёт людей в заблуждение.</p><ul>{d.items.map((r) => <ReviewCard key={r.offer_id} r={r} />)}</ul></> : <p className="py-6 text-muted">Всё разобрано.</p>}</Load>}</div></Panel>
    </>
  );
}
