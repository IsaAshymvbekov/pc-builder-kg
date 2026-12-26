import type { Metadata } from "next";
import { Admin } from "@/components/admin/admin";

export const metadata: Metadata = { title: "Управление", robots: { index: false } };
export default function Page() { return <Admin />; }
