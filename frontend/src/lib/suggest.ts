import type { BuildLine } from "./types";

/** Filters that narrow a category to what fits the current build. They land in the URL, so the
 *  person sees and can remove each one. The verdict itself always comes from the backend. */
export function suggestFilters(category: string, lines: BuildLine[]): Record<string, string> {
  const spec = (cat: string, key: string) => {
    const v = lines.find((l) => l.product.category === cat)?.product.specs.find((s) => s.key === key)?.value;
    return v === undefined ? undefined : String(v);
  };
  const wanted: Record<string, Record<string, string | undefined>> = {
    cpu: { socket: spec("motherboard", "socket") },
    motherboard: { socket: spec("cpu", "socket"), memory_type: spec("ram", "memory_type") },
    ram: { memory_type: spec("motherboard", "memory_type") },
    gpu: { length_mm_max: spec("case", "max_gpu_length_mm") },
    case: { motherboard_form_factors: spec("motherboard", "form_factor"), max_gpu_length_mm_min: spec("gpu", "length_mm") },
    cooler: { supported_sockets: spec("cpu", "socket") },
    // Nearly every case takes 120 mm, and here the cheap ones do the job.
    fan: { size_mm_min: "120", size_mm_max: "120", sort: "price_asc" },
    monitor: { sort: "price_asc" },
  };
  return Object.fromEntries(Object.entries(wanted[category] ?? {}).filter((e): e is [string, string] => e[1] !== undefined));
}

export function pickHref(category: string, lines: BuildLine[], replace?: string) {
  const p = new URLSearchParams({ ...suggestFilters(category, lines.filter((l) => l.product.id !== replace)), pick: "1" });
  if (replace) p.set("replace", replace);
  return `/catalog/${category}?${p}`;
}
