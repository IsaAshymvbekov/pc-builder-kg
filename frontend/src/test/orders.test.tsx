import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, expect, test, vi } from "vitest";
import { Order } from "@/components/builder/order";
import { count } from "@/lib/count";
import { orderCode, type OrderRequest } from "@/lib/orders";
import type { Evaluation } from "@/lib/types";

const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
const request: OrderRequest = { store_slug: "a", computers: 1, company: false, items: [{ product_id: "p", quantity: 1, offer_id: "o" }] };
const posted = (path: string) => vi.mocked(fetch).mock.calls.filter(([u]) => String(u).endsWith(path));
beforeEach(() => {
  sessionStorage.clear(); localStorage.clear();
  vi.stubGlobal("fetch", vi.fn(async (u: string) => u.endsWith("/orders") ? json({ code: "PCBG-000007", total_kgs: "100" }, 201)
    : u.endsWith("/stores") ? json([{ slug: "a", name: "A", whatsapp: "996700000000", is_demo: false, status: "active" }]) : new Response(null, { status: 204 })));
});

test("pressing twice, even at once, is one order", async () => {
  expect(await Promise.all([orderCode(request, "copy"), orderCode(request, "whatsapp")])).toEqual(["PCBG-000007", "PCBG-000007"]);
  await orderCode(request, "cart");
  expect(posted("/orders")).toHaveLength(1);
  await orderCode({ ...request, computers: 2 }, "cart");
  expect(posted("/orders")).toHaveLength(2);
});

test("WhatsApp opens with the number in the text, and without it when the server fails", async () => {
  const line = { product: { id: "p", name: "Деталь", category: "gpu" }, quantity: 1, line_total_kgs: "100", pinned: false, offer: { id: "o", store_slug: "a", store_name: "A", product_url: null } };
  const e = { lines: [line], unpriced: 0, carts: {}, store_totals: [], total_kgs: "100" } as unknown as Evaluation;
  const tab = { opener: 1 as unknown, location: { replace: vi.fn() } };
  vi.stubGlobal("open", vi.fn(() => tab));
  const show = () => render(<QueryClientProvider client={new QueryClient()}><Order evaluation={e} /></QueryClientProvider>);
  vi.mocked(fetch).mockImplementation(async (u) => String(u).endsWith("/stores") ? json([{ slug: "a", name: "A", whatsapp: "996700000000", is_demo: false, status: "active" }]) : json({}, 500));
  const first = show();
  fireEvent.click(await screen.findByText("Отправить в WhatsApp"));
  await waitFor(() => expect(tab.location.replace).toHaveBeenCalledTimes(1));
  expect(decodeURIComponent(tab.location.replace.mock.calls[0]![0])).not.toContain("PCBG");
  first.unmount();
  vi.mocked(fetch).mockImplementation(async (u) => String(u).endsWith("/stores") ? json([{ slug: "a", name: "A", whatsapp: "996700000000", is_demo: false, status: "active" }]) : json({ code: "PCBG-000007" }, 201));
  show();
  fireEvent.click(await screen.findByText("Отправить в WhatsApp"));
  await waitFor(() => expect(tab.location.replace).toHaveBeenCalledTimes(2));
  expect(decodeURIComponent(tab.location.replace.mock.calls[1]![0])).toContain("Заказ PCBG-000007");
  expect(tab.opener).toBeNull();
  expect(await screen.findByText("PCBG-000007")).toBeTruthy();
});

test("a visit is counted once a day and never for the editor", () => {
  count("visit"); count("visit");
  expect(posted("/events")).toHaveLength(1);
  localStorage.setItem("pcb-staff", "1"); count("start");
  expect(posted("/events")).toHaveLength(1);
});
