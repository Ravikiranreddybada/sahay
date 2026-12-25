import type { Metadata } from "next";
import { Console } from "@/components/console/Console";

export const metadata: Metadata = { title: "Admin console · Sahay", description: "Set up a demo organisation's assistant." };

export default async function Page({ searchParams }: { searchParams: Promise<Record<string, string | string[] | undefined>> }) {
  const { org, view, walk } = await searchParams;
  const one = (v: string | string[] | undefined) => (typeof v === "string" ? v : undefined);
  return <Console key={`${one(org)}|${one(view)}`} start={one(org)} view={one(view)} walk={one(walk)} />;
}
