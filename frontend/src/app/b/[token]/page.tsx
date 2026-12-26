import type { Metadata } from "next";
import { SharedBuild } from "@/components/builds/shared-build";

// The link is the key, so it stays out of search engines and out of the Referer of outgoing clicks.
export const metadata: Metadata = { title: "Сборка ПК", robots: { index: false }, referrer: "no-referrer" };
export default async function Page({ params }: { params: Promise<{ token: string }> }) {
  return <SharedBuild token={(await params).token} />;
}
