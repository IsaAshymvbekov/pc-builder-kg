import { api } from "./api";

const STAFF = "pcb-staff";
const today = () => new Date().toLocaleDateString("sv", { timeZone: "Asia/Bishkek" });

/** The editor's own browser stays out of the statistics. */
export const markStaff = () => { try { localStorage.setItem(STAFF, "1"); } catch { /* nothing to remember it in */ } };

/** Daily totals only: the server gets the word "visit", not who came. Once a day per browser and event. */
export function count(event: "visit" | "start" | "auto" | "product", slug?: string) {
  const key = `pcb-seen-${event}${slug ? `-${slug}` : ""}`;
  try {
    const store = slug ? sessionStorage : localStorage; // hundreds of product marks must not pile up for good
    if (localStorage.getItem(STAFF) || store.getItem(key) === today()) return;
    store.setItem(key, today());
  } catch { return; }
  void api("/events", { body: { event, slug } }).catch(() => undefined);
}
