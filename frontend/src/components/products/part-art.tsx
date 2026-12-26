/** Drawn stand-in for a missing photo. Shows what kind of part it is, never pretends to be this one. */
const L = "#8f80ff", M = "#4a5270", D = "#171a26", S = "#c9cede";
const fan = (x: number, y: number, r: number) => <g key={x + y}><circle cx={x} cy={y} r={r} fill={D} stroke={L} strokeWidth="1.5" />
  {[0, 90, 180, 270].map((a) => <path key={a} transform={`rotate(${a} ${x} ${y})`} fill={M} d={`M${x} ${y}q${r * 0.7} ${-r * 0.3} ${r * 0.2} ${-r * 0.85}q${-r * 0.4} ${r * 0.3} ${-r * 0.2} ${r * 0.85}`} />)}<circle cx={x} cy={y} r={r * 0.22} fill={S} /></g>;

const ART: Record<string, React.ReactNode> = {
  cpu: <><rect x="20" y="20" width="60" height="60" rx="5" fill={M} /><rect x="28" y="28" width="44" height="44" rx="4" fill={S} /><path d="M36 42h24M36 50h16" stroke="#7a819b" strokeWidth="3" strokeLinecap="round" /><path d="M24 24l6 0-6 6z" fill={L} /></>,
  gpu: <><rect x="8" y="30" width="84" height="38" rx="5" fill="#2d3249" stroke={L} /><path d="M12 34h72" stroke={L} strokeWidth="2.5" /><rect x="5" y="26" width="4" height="50" rx="1" fill={S} /><rect x="24" y="68" width="36" height="5" fill="#d8b45c" />{fan(30, 50, 14)}{fan(66, 50, 14)}</>,
  motherboard: <><rect x="16" y="12" width="68" height="76" rx="5" fill="#2a3150" stroke="#59628a" /><rect x="30" y="24" width="24" height="24" rx="3" fill={S} /><path d="M64 20v32M70 20v32M76 20v32" stroke={L} strokeWidth="3" /><path d="M24 62h44M24 74h44" stroke={M} strokeWidth="5" /><rect x="19" y="18" width="7" height="26" rx="2" fill={M} /></>,
  ram: <>{[30, 54].map((y) => <g key={y}><rect x="8" y={y} width="84" height="18" rx="3" fill={M} /><path d={`M8 ${y + 4}h84`} stroke={L} strokeWidth="4" /><path d={`M14 ${y + 20}h72`} stroke="#d8b45c" strokeWidth="3" strokeDasharray="3 1.5" /></g>)}</>,
  ssd: <><rect x="8" y="38" width="84" height="24" rx="3" fill="#2a3150" stroke={L} />{[16, 38, 60].map((x) => <rect key={x} x={x} y="43" width="17" height="14" rx="2" fill={D} />)}<path d="M88 41v18" stroke="#d8b45c" strokeWidth="4" /></>,
  hdd: <><rect x="22" y="10" width="56" height="80" rx="5" fill={M} /><circle cx="50" cy="42" r="23" fill={S} /><circle cx="50" cy="42" r="6" fill={M} /><path d="M66 74L52 50" stroke={L} strokeWidth="4" strokeLinecap="round" /></>,
  psu: <><rect x="10" y="22" width="80" height="56" rx="5" fill="#2d3249" stroke={M} />{fan(40, 50, 22)}<rect x="70" y="34" width="13" height="13" rx="2" fill={D} /><path d="M72 60h9" stroke={L} strokeWidth="3" strokeLinecap="round" /></>,
  case: <><rect x="24" y="8" width="52" height="82" rx="6" fill={D} stroke={M} strokeWidth="3" />{fan(62, 28, 9)}{fan(62, 50, 9)}<rect x="30" y="18" width="18" height="38" rx="2" fill="#2a3150" /><rect x="30" y="70" width="40" height="13" rx="2" fill={M} /></>,
  cooler: <><path d="M36 82v8M44 82v8M56 82v8M64 82v8" stroke="#d08a5c" strokeWidth="4" />{[0, 1, 2, 3, 4, 5, 6].map((i) => <rect key={i} x="18" y={14 + i * 10} width="64" height="5" rx="1" fill={S} opacity=".55" />)}{fan(50, 47, 28)}</>,
  fan: <><rect x="14" y="14" width="72" height="72" rx="10" fill="#2d3249" />{fan(50, 50, 32)}</>,
  monitor: <><rect x="8" y="18" width="84" height="50" rx="4" fill={D} stroke={M} strokeWidth="3" /><path d="M50 68v14M34 84h32" stroke={M} strokeWidth="4" /><path d="M16 58l20-20 14 12 26-24" stroke={L} strokeWidth="2.5" fill="none" /></>,
  peripheral: <><rect x="32" y="14" width="36" height="66" rx="18" fill="#2d3249" stroke={M} strokeWidth="2" /><path d="M50 26v12" stroke={L} strokeWidth="4" strokeLinecap="round" /></>,
};
export const PartArt = ({ category, className }: { category: string; className?: string }) =>
  <svg viewBox="0 0 100 100" aria-hidden className={className}>{ART[category] ?? ART.case}</svg>;
