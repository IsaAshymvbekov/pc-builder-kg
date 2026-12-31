import { api } from "./api";
import type { BuildLine } from "./types";

/** What makes two presses of a button the same order. */
export interface OrderRequest { store_slug: string; computers: number; company: boolean; items: { product_id: string; quantity: number; offer_id: string | null }[] }
export type Channel = "whatsapp" | "cart" | "copy";

const KEY = "pcb-orders", WAIT = 5000;
export const signature = (r: OrderRequest) => JSON.stringify([r.store_slug, r.computers, r.company, r.items.map((i) => [i.product_id, i.quantity, i.offer_id]).sort()]);
const read = (): Record<string, string> => { try { return JSON.parse(sessionStorage.getItem(KEY) ?? "{}"); } catch { return {}; } };
export const knownCode = (r: OrderRequest): string | null => (typeof window === "undefined" ? null : read()[signature(r)] ?? null);
export const itemsOf = (lines: BuildLine[]) => lines.map((l) => ({ product_id: l.product.id, quantity: l.quantity, offer_id: l.offer?.id ?? null }));

const pending = new Map<string, Promise<string | null>>();
/** The number of this order, the same for repeated presses. Null when the server is silent: buying must not depend on our bookkeeping. */
export function orderCode(r: OrderRequest, channel: Channel): Promise<string | null> {
  const key = signature(r), known = knownCode(r);
  if (known) return Promise.resolve(known);
  const running = pending.get(key);
  if (running) return running;
  const made = api<{ code: string }>("/orders", { body: { ...r, channel } }).then(({ code }) => {
    try { sessionStorage.setItem(KEY, JSON.stringify({ ...read(), [key]: code })); } catch { /* private mode: the number is still shown */ }
    return code;
  }).catch(() => null);
  const result = Promise.race([made, new Promise<null>((done) => setTimeout(() => done(null), WAIT))]).finally(() => pending.delete(key));
  pending.set(key, result);
  return result;
}

/** Browsers only allow a new tab during the press itself, so it opens empty and gets its address when the number arrives. */
export async function openWhenReady(url: Promise<string>) {
  const tab = window.open("", "_blank");
  if (tab) tab.opener = null;
  const ready = await url;
  if (tab) tab.location.replace(ready); else window.location.assign(ready);
}
