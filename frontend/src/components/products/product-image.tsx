"use client";
import { useState } from "react";
import { cx } from "@/components/ui";
import type { Product } from "@/lib/types";
import { PartArt } from "./part-art";

export function ProductImage({ product, className }: { product: Product; className?: string }) {
  const [broken, setBroken] = useState(false);
  return (
    <div className={cx("grid shrink-0 place-items-center overflow-hidden rounded-control bg-raised", className)}>
      {product.image_url && !broken
        // Shop images live on arbitrary hosts, so the Next optimiser cannot be used.
        // eslint-disable-next-line @next/next/no-img-element
        ? <img src={product.image_url} alt="" loading="lazy" referrerPolicy="no-referrer" onError={() => setBroken(true)} className="h-full w-full bg-white object-contain p-1.5" />
        : <PartArt category={product.category} className="size-[82%]" />}
    </div>
  );
}
