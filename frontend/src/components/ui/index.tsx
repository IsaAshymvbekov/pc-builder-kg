import Link from "next/link";
import type { ComponentProps, ReactNode } from "react";
import { CircleAlert, CircleCheck, CircleHelp, CircleX, Minus } from "lucide-react";
import type { Status } from "@/lib/types";

export const cx = (...c: (string | false | null | undefined)[]) => c.filter(Boolean).join(" ");

const VARIANTS = {
  primary: "bg-accent text-white hover:bg-accent-hover",
  quiet: "border border-line bg-raised hover:border-muted",
  ghost: "text-muted hover:bg-raised hover:text-ink",
};
const button = (variant: keyof typeof VARIANTS, className?: string) => cx(
  "inline-flex min-h-10 items-center justify-center gap-2 rounded-control px-4 text-sm font-medium transition-colors disabled:opacity-50",
  VARIANTS[variant], className);

export const Button = ({ variant = "quiet", className, ...p }: ComponentProps<"button"> & { variant?: keyof typeof VARIANTS }) =>
  <button type="button" {...p} className={button(variant, className)} />;
export const LinkButton = ({ variant = "quiet", className, ...p }: ComponentProps<typeof Link> & { variant?: keyof typeof VARIANTS }) =>
  <Link {...p} className={button(variant, className as string)} />;

export const STATUS_COLOR: Record<Status | "not_checked", string> = {
  compatible: "text-ok", warning: "text-warn", incompatible: "text-bad", unknown: "text-unknown", not_checked: "text-muted",
};
const ICONS = { compatible: CircleCheck, warning: CircleAlert, incompatible: CircleX, unknown: CircleHelp, not_checked: Minus };
export function StatusIcon({ status, size = 18 }: { status: Status | "not_checked"; size?: number }) {
  const Icon = ICONS[status];
  return <Icon size={size} className={cx("shrink-0", STATUS_COLOR[status])} aria-hidden />;
}

export const Panel = ({ className, ...p }: ComponentProps<"section">) =>
  <section {...p} className={cx("rounded-panel border border-line bg-panel", className)} />;

export const Skeleton = ({ className }: { className?: string }) =>
  <div aria-hidden className={cx("animate-pulse rounded-control bg-raised", className)} />;

export function Notice({ title, children, action }: { title: string; children?: ReactNode; action?: ReactNode }) {
  return (
    <div className="rounded-panel border border-dashed border-line px-6 py-10">
      <h2 className="text-lg font-semibold">{title}</h2>
      {children && <div className="mt-2 max-w-prose text-muted">{children}</div>}
      {action && <div className="mt-5 flex flex-wrap gap-3">{action}</div>}
    </div>
  );
}

export const ErrorNotice = ({ error, retry }: { error: Error; retry?: () => void }) =>
  <div role="alert"><Notice title="Не удалось загрузить" action={retry && <Button onClick={retry}>Повторить</Button>}>{error.message}</Notice></div>;
