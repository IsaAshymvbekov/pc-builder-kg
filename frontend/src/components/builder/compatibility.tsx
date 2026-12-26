"use client";
import { cx, STATUS_COLOR, StatusIcon } from "@/components/ui";
import { plural } from "@/lib/format";
import type { Compatibility, Finding } from "@/lib/types";
import { categoryOne, verdictTitle } from "@/locales/ru";

const Item = ({ f }: { f: Finding }) => (
  <li className="flex gap-3 py-3">
    <StatusIcon status={f.status} />
    <div className="min-w-0 text-sm"><p className="font-medium">{f.title}</p><p className="mt-0.5 text-muted">{f.explanation}</p>{f.suggestion && f.status !== "compatible" && <p className="mt-1">{f.suggestion}</p>}</div>
  </li>
);

export function CompatibilityReport({ report }: { report: Compatibility }) {
  if (!report.findings.length) return <p className="text-sm text-muted">Добавьте ещё одну деталь, и мы проверим, подходят ли они друг другу.</p>;
  const issues = report.findings.filter((f) => f.status !== "compatible"), good = report.findings.filter((f) => f.status === "compatible");
  return (
    <div>
      <p className={cx("flex gap-2 font-semibold", STATUS_COLOR[report.status])} role="status"><StatusIcon status={report.status} size={22} />{verdictTitle[report.status]}</p>
      {report.missing_categories.length > 0 && <p className="mt-2 text-sm text-muted">Ещё не выбраны: {report.missing_categories.map((c) => categoryOne[c]?.toLowerCase().replace("ssd", "SSD")).join(", ")}.</p>}
      {issues.length > 0 && <ul className="mt-3 divide-y divide-line">{issues.map((f, i) => <Item key={f.rule + i} f={f} />)}</ul>}
      {good.length > 0 && <details className="mt-3 border-t border-line pt-3"><summary className="text-sm text-link">{good.length} {plural(good.length, "проверка пройдена", "проверки пройдены", "проверок пройдено")}</summary><ul className="divide-y divide-line">{good.map((f, i) => <Item key={f.rule + i} f={f} />)}</ul></details>}
      {report.power && <p className="mt-3 border-t border-line pt-3 text-sm text-muted">Оценка пиковой нагрузки {report.power.load_w} Вт. Блок питания: от {report.power.recommended_w} Вт.</p>}
    </div>
  );
}
