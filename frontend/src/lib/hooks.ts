"use client";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { useSyncExternalStore } from "react";
import { useBuild } from "@/stores/build";
import { api } from "./api";
import type { Evaluation, Meta } from "./types";

export const useMeta = () => useQuery({ queryKey: ["meta"], queryFn: () => api<Meta>("/meta"), staleTime: 60_000 });

/** False until the saved build has been read from the browser, so nothing flashes as empty. */
export const useHydrated = () => useSyncExternalStore(
  (cb) => useBuild.persist.onFinishHydration(cb), () => useBuild.persist.hasHydrated(), () => false);

export function useEvaluation() {
  const items = useBuild((s) => s.items);
  const hydrated = useHydrated();
  const query = useQuery({
    queryKey: ["evaluate", items],
    queryFn: () => api<Evaluation>("/builds/evaluate", {
      body: { items: items.map(({ product_id, quantity, offer_id }) => ({ product_id, quantity, offer_id })) } }),
    enabled: hydrated && items.length > 0, placeholderData: keepPreviousData, retry: 1,
  });
  return { ...query, items, hydrated, evaluation: items.length ? query.data : undefined };
}
