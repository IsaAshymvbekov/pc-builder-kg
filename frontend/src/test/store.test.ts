import { beforeEach, expect, test } from "vitest";
import { suggestFilters, pickHref } from "@/lib/suggest";
import { ago, kgs, plural } from "@/lib/format";
import { toRows } from "@/components/charts/price-history";
import type { BuildLine } from "@/lib/types";
import { useBuild } from "@/stores/build";

const s = () => useBuild.getState();
beforeEach(() => { s().clear(); s().clearCompare(); });

test("a second CPU replaces the first, a second SSD does not", () => {
  s().add({ id: "a", category: "cpu" }); s().add({ id: "b", category: "cpu" });
  s().add({ id: "x", category: "ssd" }); s().add({ id: "y", category: "ssd" });
  expect(s().items.map((i) => i.product_id)).toEqual(["b", "x", "y"]);
});
test("adding the same kit twice raises quantity; replace swaps it", () => {
  s().add({ id: "r", category: "ram" }); s().add({ id: "r", category: "ram" });
  expect(s().items[0]!.quantity).toBe(2);
  s().add({ id: "q", category: "ram" }, { replace: "r" });
  expect(s().items).toEqual([{ product_id: "q", category: "ram", quantity: 1, offer_id: null }]);
});
test("choosing an offer keeps quantity and does not add another unit", () => {
  s().add({ id: "r", category: "ram" }); s().setQuantity("r", 2); s().add({ id: "r", category: "ram" }, { offer_id: "o1" });
  expect(s().items).toEqual([{ product_id: "r", category: "ram", quantity: 2, offer_id: "o1" }]);
});
test("build survives a reload", async () => {
  s().add({ id: "a", category: "cpu" });
  const saved = localStorage.getItem("pcb-build")!;
  useBuild.setState({ items: [] }); localStorage.setItem("pcb-build", saved);
  await useBuild.persist.rehydrate();
  expect(s().items[0]!.product_id).toBe("a");
});
test("comparison holds one category and four products", () => {
  s().toggleCompare({ id: "case", category: "case" });
  for (const id of ["1", "2", "3", "4", "5"]) s().toggleCompare({ id, category: "cpu" });
  expect(s().compare.map((c) => c.id)).toEqual(["1", "2", "3", "4"]);
});
test("the build narrows the next choice", () => {
  const line = (category: string, specs: Record<string, unknown>) => ({ product: { id: category, category, specs: Object.entries(specs).map(([key, value]) => ({ key, value })) } }) as unknown as BuildLine;
  const lines = [line("cpu", { socket: "AM5" }), line("case", { max_gpu_length_mm: 290 })];
  expect(suggestFilters("motherboard", lines)).toEqual({ socket: "AM5" });
  expect(pickHref("gpu", lines)).toBe("/catalog/gpu?length_mm_max=290&pick=1");
  expect(suggestFilters("psu", lines)).toEqual({});
});
test("Russian numbers and time", () => {
  expect([1, 2, 5, 11, 21, 112].map((n) => plural(n, "a", "b", "c"))).toEqual(["a", "b", "c", "c", "a", "c"]);
  expect(kgs("12500.00").replace(/\s/g, " ")).toBe("12 500 сом");
  expect(ago("2026-01-01T00:00:00Z", Date.parse("2026-01-01T03:00:00Z"))).toBe("3 часа назад");
});
test("price holds between changes on the chart", () => {
  const rows = toRows([{ store_name: "A", offer_id: "o", points: [{ at: new Date(0).toISOString(), price_kgs: "100", availability: "" }, { at: new Date(50).toISOString(), price_kgs: "90", availability: "" }] }], 100, 10);
  expect(rows).toEqual([{ t: 10, o: 100 }, { t: 50, o: 90 }, { t: 100, o: 90 }]);
});
