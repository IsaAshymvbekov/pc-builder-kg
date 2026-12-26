"use client";
import Link from "next/link";
import { useMutation } from "@tanstack/react-query";
import { Button, LinkButton, Notice, Skeleton } from "@/components/ui";
import { api, ApiError } from "@/lib/api";
import { ago } from "@/lib/format";
import { useHydrated } from "@/lib/hooks";
import { useBuild, type Mine } from "@/stores/build";

export default function Builds() {
  const { mine, forget } = useBuild(), hydrated = useHydrated();
  const del = useMutation({
    mutationFn: async (m: Mine) => {
      try { await api(`/builds/${m.id}`, { method: "DELETE", headers: { "X-Edit-Token": m.edit_token } }); }
      catch (e) { if (!(e instanceof ApiError && e.status === 404)) throw e; } // already gone: just forget it
      return m.id;
    }, onSuccess: forget });
  return (
    <>
      <h1 className="text-3xl font-bold tracking-tight">Мои сборки</h1>
      <p className="mb-6 mt-2 max-w-prose text-muted">Список хранится в этом браузере. Чтобы открыть сборку на другом устройстве, отправьте себе ссылку.</p>
      {del.error && <p role="alert" className="mb-4 text-bad">{del.error.message}</p>}
      {!hydrated ? <Skeleton className="h-40" /> : !mine.length ? <Notice title="Сохранённых сборок нет" action={<LinkButton href="/builder" variant="primary">Открыть конфигуратор</LinkButton>}>Соберите компьютер и нажмите «Сохранить и получить ссылку».</Notice>
        : <ul className="border-t border-line">{mine.map((m) => <li key={m.id} className="flex items-center justify-between gap-4 border-b border-line py-4">
          <div className="min-w-0"><Link href={`/b/${m.share_token}`} className="font-medium hover:text-link">{m.title}</Link><p className="text-sm text-muted">Сохранена {ago(m.saved_at)}</p></div>
          <Button variant="ghost" disabled={del.isPending} aria-label={`Удалить ${m.title}`} onClick={() => { if (confirm(`Удалить «${m.title}»? Ссылка перестанет работать.`)) del.mutate(m); }}>Удалить</Button></li>)}</ul>}
    </>
  );
}
