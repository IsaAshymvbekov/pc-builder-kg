export class ApiError extends Error {
  constructor(public status: number, message: string) { super(message); }
}

/** Browser: same-origin through the Next rewrite. Server components: straight to the backend. */
const base = typeof window === "undefined" ? (process.env.BACKEND_URL ?? "http://localhost:8000") : "";

export async function api<T>(path: string, init: { method?: string; body?: unknown; headers?: Record<string, string> } = {}): Promise<T> {
  const isForm = init.body instanceof FormData;
  let res: Response;
  try {
    res = await fetch(`${base}/api/v1${path}`, {
      method: init.method ?? (init.body === undefined ? "GET" : "POST"),
      headers: { ...(init.body !== undefined && !isForm ? { "Content-Type": "application/json" } : {}), ...init.headers },
      body: init.body === undefined ? undefined : isForm ? (init.body as FormData) : JSON.stringify(init.body),
      cache: "no-store",
    });
  } catch {
    throw new ApiError(0, "Нет связи с сервером. Проверьте интернет и повторите.");
  }
  if (res.status === 204) return undefined as T;
  const data = await res.json().catch(() => null);
  if (!res.ok) throw new ApiError(res.status, data?.error?.message ?? "Сервер не ответил. Повторите через минуту.");
  return data as T;
}
