import type { Metadata } from "next";
import { Suspense } from "react";
import { AutoBuild } from "@/components/auto-build/auto-build";
import { Skeleton } from "@/components/ui";

export const metadata: Metadata = { title: "Подбор ПК по бюджету", description: "Назовите бюджет в сомах, и мы соберём совместимый компьютер из того, что есть в магазинах Кыргызстана." };
export default function Page() { return <Suspense fallback={<Skeleton className="h-96" />}><AutoBuild /></Suspense>; }
