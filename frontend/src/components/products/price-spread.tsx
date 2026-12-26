import { cx } from "@/components/ui";
import { kgs, plural } from "@/lib/format";

/** Every shop's price as a mark on one axis: a glance shows whether shopping around pays off. */
export function PriceSpread({ prices, className }: { prices: string[]; className?: string }) {
  const v = prices.map(Number);
  const low = Math.min(...v), high = Math.max(...v);
  if (v.length < 2) return <p className={cx("text-sm text-muted", className)}>{v.length ? "Есть в одном магазине" : ""}</p>;
  const label = high > low ? `Разница до ${kgs(high - low)}` : "Цены одинаковые";
  return (
    <div className={className} role="img" aria-label={`Цены в ${v.length} магазинах: от ${kgs(low)} до ${kgs(high)}`}>
      <div className="relative mx-1.5 h-4">
        <div className="absolute inset-x-0 top-1/2 h-px bg-line" />
        {v.map((p, i) => (
          <span key={i} style={{ left: high > low ? `${((p - low) / (high - low)) * 100}%` : "0%" }}
            className={cx("absolute top-1/2 -translate-x-1/2 -translate-y-1/2 rounded-full", i === 0 ? "z-10 size-3 bg-link" : "size-2 bg-muted")} />
        ))}
      </div>
      <p className="mt-1 text-sm text-muted">{v.length} {plural(v.length, "магазин", "магазина", "магазинов")}. {label}</p>
    </div>
  );
}
