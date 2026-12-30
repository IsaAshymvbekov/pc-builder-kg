import { useEffect, useRef, useState } from "react";

/** The order a person would build in. */
const ORDER = ["case", "motherboard", "cpu", "ram", "ssd", "cooler", "psu", "gpu", "fan", "hdd"];
const STEP_MS = 210;

/** Puts the parts into the case one by one, once per visit, when the case comes into view. With reduced motion they are all there at once. */
export function useAssembly(parts: string[]) {
  const [step, setStep] = useState(0), [seen, setSeen] = useState(false), ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!ref.current || typeof IntersectionObserver === "undefined") {
      const t = setTimeout(() => setSeen(true), 0);
      return () => clearTimeout(t);
    }
    const watch = new IntersectionObserver(([e]) => { if (e?.isIntersecting) { setSeen(true); watch.disconnect(); } }, { threshold: 0.35 });
    watch.observe(ref.current);
    return () => watch.disconnect();
  }, []);
  useEffect(() => {
    const still = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
    if (!seen || step > ORDER.length) return;
    const t = setTimeout(() => setStep(still ? ORDER.length + 1 : step + 1), still ? 0 : step ? STEP_MS : 350);
    return () => clearTimeout(t);
  }, [seen, step]);
  const placed = ORDER.slice(0, step);
  return { ref, shown: parts.filter((p) => placed.includes(p) || step > ORDER.length), done: step > ORDER.length };
}
