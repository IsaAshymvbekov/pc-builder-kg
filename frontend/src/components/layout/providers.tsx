"use client";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { useEffect, useState, type ReactNode } from "react";
import { ApiError } from "@/lib/api";
import { useBuild } from "@/stores/build";

export function Providers({ children }: { children: ReactNode }) {
  const [client] = useState(() => new QueryClient({ defaultOptions: { queries: {
    staleTime: 30_000, retry: (n, e) => n < 2 && !(e instanceof ApiError && e.status >= 400 && e.status < 500),
  } } }));
  useEffect(() => {
    void useBuild.persist.rehydrate();
    // Two tabs share one build: pick up what the other tab wrote.
    const sync = (e: StorageEvent) => { if (e.key === "pcb-build") void useBuild.persist.rehydrate(); };
    window.addEventListener("storage", sync);
    return () => window.removeEventListener("storage", sync);
  }, []);
  return <QueryClientProvider client={client}>{children}</QueryClientProvider>;
}
