import type { SpecValue } from "./types";
import { cooler } from "@/locales/ru";

const money = new Intl.NumberFormat("ru-RU", { maximumFractionDigits: 2 });
export const kgs = (v: string | number) => `${money.format(Number(v))}\u00a0сом`;

export function plural(n: number, one: string, few: string, many: string) {
  const d = n % 10, h = n % 100;
  return d === 1 && h !== 11 ? one : d >= 2 && d <= 4 && (h < 12 || h > 14) ? few : many;
}

export function ago(iso: string | null, now = Date.now()) {
  if (!iso) return "не проверялась";
  const min = Math.max(0, Math.round((now - Date.parse(iso)) / 60000));
  if (min < 1) return "только что";
  if (min < 60) return `${min} ${plural(min, "минуту", "минуты", "минут")} назад`;
  const h = Math.round(min / 60);
  if (h < 48) return `${h} ${plural(h, "час", "часа", "часов")} назад`;
  const d = Math.round(h / 24);
  return `${d} ${plural(d, "день", "дня", "дней")} назад`;
}

export function specText(s: Pick<SpecValue, "key" | "unit" | "value">) {
  if (typeof s.value === "boolean") return s.value ? "Есть" : "Нет";
  if (Array.isArray(s.value)) return s.value.join(", ");
  if (s.key === "cooler_type") return cooler[String(s.value)] ?? String(s.value);
  const v = typeof s.value === "number" ? money.format(s.value) : s.value;
  return s.unit ? `${v}${s.unit === "″" ? "" : "\u00a0"}${s.unit}` : String(v);
}

/** Same fact where no label stands next to it: "6 ядер", not a bare "6". */
export function shortSpec(s: SpecValue) {
  const n = Number(s.value);
  if (typeof s.value === "boolean") return `${s.label}: ${specText(s).toLowerCase()}`;
  if (s.key === "cores") return `${n} ${plural(n, "ядро", "ядра", "ядер")}`;
  if (s.key === "modules_count") return `${n} ${plural(n, "модуль", "модуля", "модулей")}`;
  if (s.key === "capacity_gb" && n >= 1000) return `${money.format(n / 1000)}\u00a0ТБ`;
  if (s.key === "max_gpu_length_mm" || s.key === "max_cooler_height_mm") return `${s.key[4] === "g" ? "видеокарта" : "кулер"} до ${specText(s)}`;
  if (s.key === "radiator_size") return `радиатор ${s.value} мм`;
  return specText(s);
}

/** The three or four facts people actually choose by. */
const KEY_SPECS: Record<string, string[]> = {
  monitor: ["diagonal", "resolution", "refresh_rate", "panel"],
  cpu: ["socket", "cores", "boost_clock", "integrated_graphics"], gpu: ["gpu_chip", "vram_gb", "length_mm", "board_power"],
  motherboard: ["socket", "chipset", "form_factor", "memory_type"], ram: ["memory_type", "capacity_gb", "modules_count", "speed_mhz"],
  ssd: ["form_factor", "interface", "capacity_gb", "read_speed"], hdd: ["capacity_gb", "rpm"],
  psu: ["wattage", "efficiency_rating", "modularity"], case: ["motherboard_form_factors", "max_gpu_length_mm", "max_cooler_height_mm"],
  cooler: ["cooler_type", "height_mm", "radiator_size", "tdp_rating"], fan: ["size_mm", "connector"],
};
export const keySpecs = (category: string, specs: SpecValue[]) =>
  (KEY_SPECS[category] ?? []).flatMap((k) => specs.find((s) => s.key === k) ?? []);
