import { useRouter } from "next/navigation";
import type { AutoPlan } from "@/lib/types";
import { useBuild } from "@/stores/build";

/** Puts a ready build into the configurator, asking before it replaces somebody's own work. */
export function useOpenPlan() {
  const router = useRouter(), { load, items } = useBuild();
  return (plan: AutoPlan) => {
    if (items.length && !confirm("Заменить детали, которые сейчас в конфигураторе?")) return;
    const category = (id: string) => plan.evaluation.lines.find((l) => l.product.id === id)!.product.category;
    load(plan.parts.map((p) => ({ product_id: p.product_id, quantity: p.quantity, offer_id: p.offer_id, category: category(p.product_id) })));
    router.push("/builder");
  };
}
