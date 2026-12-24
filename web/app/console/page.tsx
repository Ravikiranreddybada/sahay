import type { Metadata } from "next";
import { Console } from "@/components/console/Console";

export const metadata: Metadata = { title: "Admin console · Sahay", description: "Set up a demo organisation's assistant." };

export default async function Page({ searchParams }: { searchParams: Promise<Record<string, string | string[] | undefined>> }) {
  const { org } = await searchParams;
  return <Console start={typeof org === "string" ? org : undefined} />;
}
