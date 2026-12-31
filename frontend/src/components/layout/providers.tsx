"use client";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { useEffect, useState, type ReactNode } from "react";
import { ApiError } from "@/lib/api";
import { count } from "@/lib/count";
import { useBuild } from "@/stores/build";

export function Providers({ children }: { children: ReactNode }) {
  const [client] = useState(() => new QueryClient({ defaultOptions: { queries: {
    staleTime: 30_000, retry: (n, e) => n < 2 && !(e instanceof ApiError && e.status >= 400 && e.status < 500),
  } } }));
  useEffect(() => {
    if (location.pathname !== "/admin") count("visit");
    void useBuild.persist.rehydrate();
    // Two tabs share one build: pick up what the other tab wrote.
    const sync = (e: StorageEvent) => { if (e.key === "pcb-build") void useBuild.persist.rehydrate(); };
    window.addEventListener("storage", sync);
    const started = useBuild.subscribe((now, before) => { if (useBuild.persist.hasHydrated() && now.items.length > before.items.length) count("start"); });
    return () => { window.removeEventListener("storage", sync); started(); };
  }, []);
  return <QueryClientProvider client={client}>{children}</QueryClientProvider>;
}
