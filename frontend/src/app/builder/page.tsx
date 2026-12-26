import type { Metadata } from "next";
import { Builder } from "@/components/builder/builder";

export const metadata: Metadata = { title: "Конфигуратор ПК" };
export default function Page() { return <Builder />; }
