import type { Metadata } from "next";
import { MessageCircle, Send } from "lucide-react";
import { AUTHOR, GITHUB, TELEGRAM, WHATSAPP } from "@/lib/site";

export const metadata: Metadata = { title: "О проекте", description: `PC Builder KG: кто сделал сайт, откуда цены и как связаться. Автор ${AUTHOR}.` };

const FACTS = [
  ["Откуда цены", "С сайтов магазинов Кыргызстана, примерно раз в сутки. Цена у нас примерная, окончательную называет магазин."],
  ["Как проверяется совместимость", "По характеристикам деталей: сокет, память, размеры, питание. Если магазин чего-то не указал, мы пишем «нет данных», а не «подходит»."],
  ["Кто продаёт", "Магазины. Мы не принимаем оплату и не доставляем: готовый список уходит в выбранный вами магазин."],
  ["От чего зависит порядок товаров", "От класса и цены самих товаров. Магазины не платят за место в списке."],
  ["Что мы знаем о вас", "Ничего личного. Сайт считает посещения и заказы, но не спрашивает и не хранит имена и телефоны."],
] as const;

export default function About() {
  return (
    <div className="max-w-3xl">
      <h1 className="text-3xl font-bold tracking-tight">О проекте</h1>
      <p className="mt-4 text-lg">PC Builder KG помогает собрать компьютер из деталей, которые продаются в Кыргызстане: сравнить цены магазинов, проверить, что всё подходит друг к другу, и отправить заказ.</p>
      <dl className="mt-10 divide-y divide-line border-y border-line">{FACTS.map(([q, a]) => (
        <div key={q} className="grid gap-x-8 gap-y-1 py-5 sm:grid-cols-[14rem_1fr]"><dt className="font-semibold">{q}</dt><dd className="text-muted">{a}</dd></div>))}</dl>
      <section className="mt-10 rounded-panel bg-raised p-6">
        <h2 className="text-xl font-semibold">Автор: {AUTHOR}</h2>
        <p className="mt-2 text-muted">Придумал и развивает проект. Пишите, если нашли ошибку в цене или характеристиках, или если у вас магазин и вы хотите появиться на сайте.</p>
        <div className="mt-5 flex flex-wrap items-center gap-x-6 gap-y-3">
          <a href={`https://t.me/${TELEGRAM}`} target="_blank" rel="noopener noreferrer" className="inline-flex min-h-11 items-center gap-2 rounded-control bg-accent px-4 text-sm font-medium text-white hover:bg-accent-hover"><Send size={16} aria-hidden />Написать в Telegram</a>
          <a href={`https://wa.me/${WHATSAPP}`} target="_blank" rel="noopener noreferrer" className="inline-flex min-h-11 items-center gap-2 rounded-control border border-muted/40 px-4 text-sm font-medium hover:border-muted"><MessageCircle size={16} aria-hidden />WhatsApp</a>
          <span className="text-sm text-muted">@{TELEGRAM}, +996 551 80 50 30</span>
          <a href={GITHUB} target="_blank" rel="noopener noreferrer" className="text-sm text-link">Код на GitHub</a>
        </div>
      </section>
    </div>
  );
}
