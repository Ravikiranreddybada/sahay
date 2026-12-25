import type { Metadata } from "next";
import { WidgetChat } from "@/components/widget/WidgetChat";

export const metadata: Metadata = { title: "Chat", robots: { index: false } };

export default async function Page({ params }: { params: Promise<{ key: string }> }) {
  return <WidgetChat id={(await params).key} />;
}
