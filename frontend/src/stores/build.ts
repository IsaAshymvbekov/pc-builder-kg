import { create } from "zustand";
import { persist } from "zustand/middleware";

export interface Item { product_id: string; category: string; quantity: number; offer_id: string | null }
export interface Mine { id: string; title: string; share_token: string; edit_token: string; saved_at: string }

/** Several different products are allowed only here; everywhere else a new choice replaces the old. */
export const MULTIPLE = ["ram", "ssd", "hdd", "fan", "monitor"];
export const COMPARE_LIMIT = 4;

interface State {
  items: Item[];
  /** The saved build being edited, if any. */
  editing: string | null;
  mine: Mine[];
  compare: { id: string; category: string }[];
  add: (p: { id: string; category: string }, opts?: { offer_id?: string | null; replace?: string | null }) => void;
  remove: (id: string) => void;
  setQuantity: (id: string, q: number) => void;
  setOffer: (id: string, offer_id: string | null) => void;
  setOffers: (offers: Record<string, string> | null) => void;
  load: (items: Item[], editing?: string | null) => void;
  clear: () => void;
  remember: (m: Mine) => void;
  forget: (id: string) => void;
  toggleCompare: (p: { id: string; category: string }) => void;
  clearCompare: () => void;
}

export const useBuild = create<State>()(persist((set) => ({
  items: [], editing: null, mine: [], compare: [],
  add: (p, { offer_id = null, replace = null } = {}) => set((s) => {
    const same = s.items.find((i) => i.product_id === p.id);
    if (same && replace !== p.id && MULTIPLE.includes(p.category) && !offer_id)
      return { items: s.items.map((i) => (i === same ? { ...i, quantity: Math.min(16, i.quantity + 1) } : i)) };
    const item: Item = { product_id: p.id, category: p.category, quantity: same?.quantity ?? 1, offer_id };
    const rest = s.items.filter((i) => i.product_id !== p.id && i.product_id !== replace
      && (MULTIPLE.includes(p.category) || i.category !== p.category));
    return { items: [...rest, item] };
  }),
  remove: (id) => set((s) => ({ items: s.items.filter((i) => i.product_id !== id) })),
  setQuantity: (id, q) => set((s) => ({
    items: s.items.map((i) => (i.product_id === id ? { ...i, quantity: Math.min(16, Math.max(1, q)) } : i)) })),
  setOffer: (id, offer_id) => set((s) => ({ items: s.items.map((i) => (i.product_id === id ? { ...i, offer_id } : i)) })),
  setOffers: (offers) => set((s) => ({ items: s.items.map((i) => ({ ...i, offer_id: offers?.[i.product_id] ?? null })) })),
  load: (items, editing = null) => set({ items, editing }),
  clear: () => set({ items: [], editing: null }),
  remember: (m) => set((s) => ({ mine: [m, ...s.mine.filter((x) => x.id !== m.id)], editing: m.id })),
  forget: (id) => set((s) => ({ mine: s.mine.filter((x) => x.id !== id), editing: s.editing === id ? null : s.editing })),
  toggleCompare: (p) => set((s) => {
    if (s.compare.some((c) => c.id === p.id)) return { compare: s.compare.filter((c) => c.id !== p.id) };
    const same = s.compare.filter((c) => c.category === p.category); // comparing a CPU with a case makes no sense
    return { compare: same.length >= COMPARE_LIMIT ? same : [...same, { id: p.id, category: p.category }] };
  }),
  clearCompare: () => set({ compare: [] }),
}), { name: "pcb-build", version: 1, skipHydration: true }));
