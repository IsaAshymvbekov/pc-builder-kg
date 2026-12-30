"use client";
import { useState } from "react";
import { cx } from "@/components/ui";
import type { Product } from "@/lib/types";
import { PartArt } from "./part-art";

export function ProductImage({ product, className }: { product: Product; className?: string }) {
  const [failed, setFailed] = useState(0), src = product.image_urls[failed];
  return (
    <div className={cx("grid shrink-0 place-items-center overflow-hidden rounded-control bg-raised", className)}>
      {src
        // Shop images live on arbitrary hosts, so the Next optimiser cannot be used.
        // Several shops may show the same thing: a dead address falls through to the next one.
        // eslint-disable-next-line @next/next/no-img-element
        ? <img key={src} src={src} alt="" loading="lazy" referrerPolicy="no-referrer" onError={() => setFailed(failed + 1)} className="h-full w-full bg-white object-contain p-1.5" />
        : <PartArt category={product.category} className="size-[82%]" />}
    </div>
  );
}
