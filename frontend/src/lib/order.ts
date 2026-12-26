import { kgs } from "./format";
import type { BuildLine } from "./types";

export interface StoreOrder { slug: string; name: string; lines: BuildLine[]; total: number }

/** The build split by the shop each part is bought in. Parts without a valid price are left out. */
export function splitByStore(lines: BuildLine[]): StoreOrder[] {
  const map = new Map<string, StoreOrder>();
  for (const line of lines) {
    if (!line.offer || !line.line_total_kgs) continue;
    const o = map.get(line.offer.store_slug) ?? { slug: line.offer.store_slug, name: line.offer.store_name, lines: [], total: 0 };
    o.lines.push(line);
    o.total += Number(line.line_total_kgs);
    map.set(o.slug, o);
  }
  return [...map.values()].sort((a, b) => b.total - a.total);
}

const plain = (v: string | number) => kgs(v).replace(/\u00a0/g, " ");

export function orderText(o: StoreOrder) {
  return ["Здравствуйте! Хочу заказать комплектующие для ПК:", "",
    ...o.lines.map((l, i) => [`${i + 1}. ${l.product.name}${l.quantity > 1 ? `, ${l.quantity} шт.` : ""} (${plain(l.line_total_kgs!)})`, l.offer!.product_url].filter(Boolean).join("\n")),
    "", `Итого: ${plain(o.total)}`, "Подскажите, всё ли есть в наличии и актуальна ли цена?"].join("\n");
}

export const whatsappLink = (phone: string, text: string) => `https://wa.me/${phone}?text=${encodeURIComponent(text)}`;
