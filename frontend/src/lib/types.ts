export type Status = "compatible" | "warning" | "incompatible" | "unknown";
export type Freshness = "fresh" | "aging" | "stale" | "unknown";

export interface Offer {
  id: string; store_slug: string; store_name: string; price_kgs: string; old_price_kgs: string | null;
  availability: string; condition: string; freshness: Freshness; last_checked_at: string | null;
  product_url: string | null; is_valid: boolean; can_choose: boolean;
}
export interface SpecValue { key: string; label: string; unit: string; value: string | number | boolean | string[]; source: string }
export interface Product {
  id: string; slug: string; category: string; brand: string; model: string; name: string; image_urls: string[];
  is_demo: boolean; specs: SpecValue[]; best_offer: Offer | null; offer_prices: string[]; offers_total: number;
  last_known: Offer | null;
}
export interface ProductDetail extends Product {
  description: string | null; manufacturer_part_number: string | null; gtin: string | null; offers: Offer[];
  missing_specs: { key: string; label: string }[];
}
export interface ProductPage { items: Product[]; total: number; page: number; page_size: number }
export interface Category { slug: string; name: string; count: number; in_builder: boolean; required: boolean; multiple: boolean }
export interface Meta { demo_mode: boolean; categories: Category[] }
export interface SpecFacet {
  key: string; label: string; unit: string; kind: string; values: { value: string; count: number }[];
  min: number | null; max: number | null;
}
export interface Facets {
  brands: { value: string; count: number }[]; price_min: string | null; price_max: string | null; specs: SpecFacet[];
}
export interface HistorySeries { store_name: string; offer_id: string; points: { at: string; price_kgs: string; availability: string }[] }
export interface Store { slug: string; name: string; website_url: string | null; whatsapp: string | null; status: string; status_note: string | null; is_demo: boolean; last_sync_at: string | null }

export interface Finding {
  rule: string; status: Status; severity: string; title: string; explanation: string; affected: string[];
  suggestion: string | null; missing: string[];
}
export interface Power { load_w: number; recommended_w: number; vendor_recommended_w: number | null }
export interface Compatibility { status: Status; findings: Finding[]; missing_categories: string[]; power: Power | null }
export interface BuildLine {
  product: Product; quantity: number; offer: Offer | null; pinned: boolean; pin_lost: boolean;
  line_total_kgs: string | null; saved_price_kgs: string | null;
}
export interface Evaluation {
  lines: BuildLine[]; total_kgs: string; unpriced: number; carts: Record<string, string>;
  store_totals: { store_slug: string; store_name: string; cart_url: string | null; offers: Record<string, string>; covered: number; total_kgs: string }[]; compatibility: Compatibility;
}
export interface AutoPlan {
  style: string; title: string; summary: string; evaluation: Evaluation;
  parts: { product_id: string; offer_id: string | null; quantity: number; reason: string }[];
}
export interface AutoBuild { plans: AutoPlan[]; closest: AutoPlan | null; problem: string | null; advice: string[] }
export interface Showcase {
  builds: { title: string; budget_kgs: string | null; resolution: string; plan: AutoPlan }[];
  gpus: Product[]; cpus: Product[];
}
export interface SavedBuild {
  id: string; title: string; share_token: string; saved_total_kgs: string; created_at: string; updated_at: string;
  evaluation: Evaluation;
}
export interface Verdict { status: Status | "not_checked"; reasons: string[] }
