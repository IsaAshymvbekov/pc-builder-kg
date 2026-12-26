"use client";
import { useState } from "react";
import { cx } from "@/components/ui";
import type { Product } from "@/lib/types";
import { CategoryIcon } from "./category-icon";

export function ProductImage({ product, className, icon = 28 }: { product: Product; className?: string; icon?: number }) {
  const [broken, setBroken] = useState(false);
  return (
    <div className={cx("grid shrink-0 place-items-center overflow-hidden rounded-control bg-raised text-muted", className)}>
      {product.image_url && !broken
        // Shop images live on arbitrary hosts, so the Next optimiser cannot be used.
        // eslint-disable-next-line @next/next/no-img-element
        ? <img src={product.image_url} alt="" loading="lazy" referrerPolicy="no-referrer" onError={() => setBroken(true)} className="h-full w-full bg-white object-contain" />
        : <CategoryIcon category={product.category} size={icon} />}
    </div>
  );
}
