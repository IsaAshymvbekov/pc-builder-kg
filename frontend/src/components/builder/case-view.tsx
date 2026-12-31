"use client";
import type { MouseEvent, ReactNode } from "react";
import { categoryOne } from "@/locales/ru";

const METAL = "#3b4259", DARK = "#1d2130", EDGE = "#8f80ff";

function Fan({ x, y, r }: { x: number; y: number; r: number }) {
  return (
    <g>
      <circle cx={x} cy={y} r={r} fill={DARK} stroke={EDGE} strokeWidth="2" />
      <g className="blades">{[0, 60, 120, 180, 240, 300].map((a) => <path key={a} transform={`rotate(${a} ${x} ${y})`} fill={METAL}
        d={`M${x} ${y - r * 0.2} C ${x + r * 0.5} ${y - r * 0.35}, ${x + r * 0.55} ${y - r * 0.75}, ${x + r * 0.1} ${y - r * 0.86} C ${x + r * 0.2} ${y - r * 0.55}, ${x} ${y - r * 0.4}, ${x} ${y - r * 0.2}Z`} />)}</g>
      <circle cx={x} cy={y} r={r * 0.24} fill="#2a2f42" stroke={EDGE} />
    </g>
  );
}

/** The build as a picture. It repeats the list beside it, so screen readers skip it. */
export function CaseView({ chosen, bad = [], liquid, onPick, className, power, hot, onHot }: {
  chosen: string[]; bad?: string[]; liquid?: boolean; onPick: (category: string) => void; className?: string;
  /** "off" is a dark, still machine; "on" lights it and runs the fans for a while. Unset: lit and still. */
  power?: "off" | "on"; hot?: string | null; onHot?: (category: string | null) => void;
}) {
  const on = (c: string) => chosen.includes(c);
  const part = (c: string, ghost: ReactNode, solid: ReactNode) => (
    <g key={c} className="part" data-cat={c} data-on={on(c)} data-bad={bad.includes(c)} data-hot={hot === c} onPointerEnter={() => onHot?.(c)} onPointerLeave={() => onHot?.(null)} onClick={(e: MouseEvent) => { e.stopPropagation(); onPick(c); }}>
      <title>{categoryOne[c]}</title><g className="ghost" strokeWidth="1.5">{ghost}</g><g className="solid">{solid}</g><g className="halo">{ghost}</g>
    </g>
  );
  const label = (c: string, x: number, y: number) => !on(c) && <text x={x} y={y} textAnchor="middle" fontSize={c === "fan" ? 11 : 13} fill="#a5abc0" pointerEvents="none">{categoryOne[c]}</text>;
  const box = (x: number, y: number, w: number, h: number, r = 6) => <rect x={x} y={y} width={w} height={h} rx={r} />;
  return (
    <svg viewBox="0 0 480 500" aria-hidden className={className} data-power={power} data-focus={hot ?? undefined}>
      {part("case", box(20, 12, 440, 462, 20), <>
        <rect x="20" y="12" width="440" height="462" rx="20" fill="#141722" stroke="#4a5270" strokeWidth="5" />
        <path d="M44 480h52M384 480h52" stroke="#4a5270" strokeWidth="10" strokeLinecap="round" /><path d="M36 372H444" stroke="#313748" strokeWidth="3" />
      </>)}
      {part("motherboard", box(44, 36, 272, 316, 10), <>
        <rect x="44" y="36" width="272" height="316" rx="10" fill="#202539" stroke="#59628a" strokeWidth="1.5" />
        <path d="M60 60v52h26M60 320h70v-22h40M300 330h-60v-24M96 200H60v-40M290 60h12v44" fill="none" stroke="#3d4668" strokeWidth="2" />
        <rect x="52" y="52" width="26" height="92" rx="4" fill={METAL} /><rect x="92" y="44" width="88" height="20" rx="4" fill={METAL} />
        <rect x="226" y="312" width="44" height="30" rx="4" fill={METAL} />
      </>)}
      {part("cpu", box(104, 82, 76, 76), <>
        <rect x="104" y="82" width="76" height="76" rx="6" fill="#59628a" /><rect x="114" y="92" width="56" height="56" rx="4" fill="#c9cede" />
        <path d="M124 108h30M124 118h22" stroke="#7a819b" strokeWidth="3" strokeLinecap="round" />
      </>)}
      {part("ram", <>{[222, 242, 262, 282].map((x) => <rect key={x} x={x} y="60" width="12" height="124" rx="2" />)}</>, <>
        {[242, 282].map((x) => <g key={x}><rect x={x} y="60" width="12" height="124" rx="2" fill={METAL} stroke={EDGE} /><rect x={x + 2} y="64" width="8" height="26" rx="2" fill={EDGE} /></g>)}
      </>)}
      {part("ssd", box(104, 196, 112, 20, 4), <>
        <rect x="104" y="196" width="112" height="20" rx="3" fill="#2f3650" stroke={EDGE} />{[112, 140, 168].map((x) => <rect key={x} x={x} y="200" width="22" height="12" rx="2" fill="#12141d" />)}
      </>)}
      {part("cooler", <circle cx="142" cy="120" r="54" />, liquid
        ? <><circle cx="142" cy="120" r="40" fill={DARK} stroke={EDGE} strokeWidth="4" /><circle cx="142" cy="120" r="24" fill="#2b2568" /><path d="M176 98C206 60 300 70 352 60M180 112C220 86 300 92 352 84" stroke="#4a5270" strokeWidth="9" fill="none" strokeLinecap="round" /></>
        : <><rect x="84" y="62" width="116" height="116" rx="8" fill="#2a2f42" stroke="#59628a" /><Fan x={142} y={120} r={52} /></>)}
      {/* The cooler hides the processor, so its middle belongs to the processor: point there and the cooler steps aside. */}
      {on("cooler") && on("cpu") && <circle cx="142" cy="120" r="26" fill="transparent" className="cpu-spot" onPointerEnter={() => onHot?.("cpu")} onPointerLeave={() => onHot?.(null)}
        onClick={(e) => { e.stopPropagation(); onPick("cpu"); }}><title>{categoryOne.cpu}</title></circle>}
      {part("gpu", box(60, 234, 296, 64, 8), <>
        <rect x="60" y="234" width="296" height="64" rx="8" fill="#2d3249" stroke={EDGE} strokeWidth="1.5" /><path d="M60 242H340" stroke={EDGE} strokeWidth="3" />
        <rect x="50" y="228" width="8" height="80" rx="2" fill="#c9cede" /><Fan x={108} y={269} r={24} /><Fan x={184} y={269} r={24} /><Fan x={260} y={269} r={24} /><rect x="308" y="254" width="32" height="30" rx="4" fill={DARK} />
      </>)}
      {part("fan", <>{[88, 190, 292].map((y) => <circle key={y} cx="408" cy={y} r="42" />)}</>, <>{[88, 190, 292].map((y) => <Fan key={y} x={408} y={y} r={42} />)}</>)}
      {part("psu", box(40, 388, 176, 74, 8), <>
        <rect x="40" y="388" width="176" height="74" rx="8" fill="#2a2f42" stroke="#59628a" strokeWidth="1.5" /><circle cx="90" cy="425" r="28" fill={DARK} stroke={EDGE} strokeWidth="2" />
        <path d="M66 425h48M90 401v48M73 408l34 34M107 408l-34 34" stroke="#59628a" strokeWidth="2" /><rect x="136" y="410" width="62" height="30" rx="4" fill="#12141d" /><path d="M150 425h34" stroke={EDGE} strokeWidth="3" strokeLinecap="round" />
      </>)}
      {part("hdd", box(300, 394, 132, 62, 6), <>
        <rect x="300" y="394" width="132" height="62" rx="6" fill={METAL} stroke="#59628a" /><circle cx="348" cy="425" r="22" fill="#c9cede" /><circle cx="348" cy="425" r="6" fill={METAL} /><path d="M392 408l-30 14" stroke="#12141d" strokeWidth="5" strokeLinecap="round" />
      </>)}
      <path className="cable" pathLength={1} data-on={on("psu") && on("gpu")} d="M216 410C300 400 366 360 340 298" />
      <path className="cable" pathLength={1} data-on={on("psu") && on("motherboard")} d="M216 432C280 440 344 380 316 330" />
      {label("gpu", 208, 271)}{label("psu", 128, 430)}{label("hdd", 366, 430)}{!on("cooler") && label("cpu", 142, 125)}{label("ssd", 160, 211)}{label("fan", 408, 194)}
    </svg>
  );
}
