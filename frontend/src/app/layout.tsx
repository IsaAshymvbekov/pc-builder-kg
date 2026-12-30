import "@fontsource-variable/inter";
import "@fontsource-variable/geologica";
import "./globals.css";
import type { Metadata, Viewport } from "next";
import Link from "next/link";
import type { ReactNode } from "react";
import { COPYRIGHT } from "@/lib/site";
import { Header } from "@/components/layout/header";
import { Providers } from "@/components/layout/providers";

export const metadata: Metadata = {
  title: { default: "PC Builder KG: сборка ПК и цены в Кыргызстане", template: "%s | PC Builder KG" },
  description: "Сравните цены на комплектующие в магазинах Кыргызстана, проверьте совместимость и соберите свой компьютер.",
};
export const viewport: Viewport = { themeColor: "#11131b" };

export default function Layout({ children }: { children: ReactNode }) {
  return (
    <html lang="ru"><body className="flex min-h-dvh flex-col"><Providers>
      <Header />
      <main className="mx-auto w-full max-w-7xl flex-1 px-4 py-8 sm:px-6">{children}</main>
      <footer className="mt-12 border-t border-line">
        <div className="mx-auto flex max-w-7xl flex-wrap justify-between gap-3 px-4 py-6 text-sm text-muted sm:px-6">
          <p className="max-w-prose">Цены в сомах, примерные: мы обновляем их не чаще раза в несколько часов. Окончательную цену и наличие подтверждает магазин.</p>
          <div className="space-y-1 sm:text-right"><p>{COPYRIGHT}</p><Link href="/admin" className="hover:text-ink">Для редакторов</Link></div>
        </div>
      </footer>
    </Providers></body></html>
  );
}
