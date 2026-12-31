import { CaseView } from "@/components/builder/case-view";
import { ProductImage } from "@/components/products/product-image";
import { act, cleanup, fireEvent, render, renderHook, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, test, vi } from "vitest";
import { CompatibilityReport } from "@/components/builder/compatibility";
import { useAssembly } from "@/components/home/use-assembly";
import { OffersTable } from "@/components/products/offers-table";
import { ProductRow } from "@/components/products/product-row";
import type { Finding, Offer, Product } from "@/lib/types";

afterEach(cleanup);
const offer = (o: Partial<Offer>): Offer => ({ id: "o", store_slug: "s", store_name: "Shop", price_kgs: "100.00", old_price_kgs: null, availability: "in_stock", condition: "new", freshness: "fresh", last_checked_at: new Date().toISOString(), product_url: null, is_valid: true, can_choose: true, ...o });
const product: Product = { id: "p", slug: "p", category: "cpu", brand: "AMD", model: "X", name: "AMD X", image_urls: [], is_demo: false, specs: [], best_offer: null, offer_prices: [], offers_total: 1, last_known: offer({ is_valid: false, can_choose: false, freshness: "stale" }) };

test("a stale price is never shown as the current one", () => {
  render(<ul><ProductRow product={product} selectable onSelect={() => {}} /></ul>);
  expect(screen.getByText("Актуальной цены нет")).toBeTruthy();
});
test("only valid offers can be chosen", async () => {
  const choose = vi.fn();
  render(<OffersTable offers={[offer({ id: "a" }), offer({ id: "b", store_name: "Old", is_valid: false, can_choose: false, freshness: "stale" })]} onChoose={choose} />);
  const buttons = screen.getAllByRole("button");
  expect(buttons).toHaveLength(1);
  await userEvent.click(buttons[0]!);
  expect(choose.mock.calls[0]![0].id).toBe("a");
});
test("unknown is announced as unknown, not as success", () => {
  const f: Finding = { rule: "r", status: "unknown", severity: "critical", title: "Длина видеокарты", explanation: "Нет данных", affected: [], suggestion: "Сверьте", missing: [] };
  render(<CompatibilityReport report={{ status: "unknown", findings: [f], missing_categories: ["psu"], power: null }} />);
  expect(screen.getByRole("status").textContent).toContain("не хватает данных");
  expect(screen.queryByText(/совместимы$/)).toBeNull();
});
test("selecting a product calls back with it", async () => {
  const pick = vi.fn();
  render(<ul><ProductRow product={product} selectable onSelect={pick} verdict={{ status: "incompatible", reasons: ["Процессор — AM5, плата — AM4."] }} /></ul>);
  expect(screen.getByText(/плата — AM4/)).toBeTruthy();
  await userEvent.click(screen.getByRole("button", { name: /В сборку/ }));
  expect(pick).toHaveBeenCalledWith(product);
});

test("a dead photo gives way to the next shop's, then to the drawing", () => {
  const { container } = render(<ProductImage product={{ ...product, image_urls: ["https://a/1.jpg", "https://b/2.jpg"] }} />);
  const img = () => container.querySelector("img");
  expect(img()!.src).toBe("https://a/1.jpg");
  fireEvent.error(img()!);
  expect(img()!.src).toBe("https://b/2.jpg");
  fireEvent.error(img()!);
  expect(img()).toBeNull();
  expect(container.querySelector("svg")).not.toBeNull();
});

test("a used offer can be taken by hand but is never the best price", () => {
  const choose = vi.fn();
  render(<OffersTable offers={[offer({ id: "u", condition: "used", is_valid: false, store_name: "Used" })]} onChoose={choose} />);
  expect(screen.getByText("Б/у")).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: "Взять в Used" }));
  expect(choose).toHaveBeenCalled();
});

test("the home page machine is assembled part by part and then switched on", () => {
  vi.useFakeTimers();
  const { result } = renderHook(() => useAssembly(["gpu", "case", "cpu"]));
  expect(result.current).toMatchObject({ shown: [], done: false });
  act(() => { vi.advanceTimersByTime(0); });
  act(() => { vi.advanceTimersByTime(350); });
  expect(result.current.shown).toEqual(["case"]);
  for (let i = 0; i < 12; i++) act(() => { vi.advanceTimersByTime(210); });
  expect(result.current).toMatchObject({ shown: ["gpu", "case", "cpu"], done: true });
  vi.useRealTimers();
});

test("the processor under the cooler can be reached", () => {
  const onHot = vi.fn(), onPick = vi.fn();
  const { container } = render(<CaseView chosen={["cpu", "cooler"]} onPick={onPick} onHot={onHot} power="on" />);
  const spot = container.querySelector(".cpu-spot")!;
  fireEvent.pointerEnter(spot);
  fireEvent.click(spot);
  expect(onHot).toHaveBeenLastCalledWith("cpu");
  expect(onPick).toHaveBeenCalledWith("cpu");
});

test("pointing at a part in the drawing reports it, and the pointed part is marked", () => {
  const onHot = vi.fn();
  const { container } = render(<CaseView chosen={["case", "gpu"]} onPick={() => undefined} hot="gpu" onHot={onHot} power="on" />);
  const part = container.querySelector('.part[data-hot="true"]')!;
  expect(part.querySelector("title")!.textContent).toBe("Видеокарта");
  expect(part.querySelector(".halo")!.children.length).toBeGreaterThan(0);
  fireEvent.pointerEnter(part);
  expect(onHot).toHaveBeenCalledWith("gpu");
});
