"use client";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import type { ReactNode } from "react";
import { ErrorNotice, Skeleton } from "@/components/ui";
import { api } from "@/lib/api";

/** Any admin action: send, then refresh everything the admin sees. */
export function useAction<T = void>(fn: (v: T) => Promise<unknown>) {
  const qc = useQueryClient();
  return useMutation({ mutationFn: fn, onSuccess: () => qc.invalidateQueries() });
}
export const Problem = ({ error }: { error: Error | null }) => error && <p role="alert" className="mt-2 text-sm text-bad">{error.message}</p>;

export function Load<T>({ path, children }: { path: string; children: (d: T) => ReactNode }) {
  const q = useQuery({ queryKey: ["admin", path], queryFn: () => api<T>(`/admin${path}`) });
  return q.error ? <ErrorNotice error={q.error} retry={() => q.refetch()} /> : q.data ? <>{children(q.data)}</> : <Skeleton className="h-48" />;
}
