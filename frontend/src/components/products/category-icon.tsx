import { Box, Cable, CircuitBoard, Cpu, Fan, Gpu, HardDrive, MemoryStick, Monitor, Mouse, Snowflake, SquareStack } from "lucide-react";

const ICONS = { cpu: Cpu, gpu: Gpu, motherboard: CircuitBoard, ram: MemoryStick, ssd: SquareStack, hdd: HardDrive, psu: Cable,
  case: Box, cooler: Snowflake, fan: Fan, monitor: Monitor, peripheral: Mouse } as const;

export function CategoryIcon({ category, size = 22 }: { category: string; size?: number }) {
  const Icon = ICONS[category as keyof typeof ICONS] ?? Box;
  return <Icon size={size} strokeWidth={1.5} aria-hidden />;
}
