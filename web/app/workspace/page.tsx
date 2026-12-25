import type { Metadata } from "next";
import { Workspace } from "@/components/workspace/Workspace";

export const metadata: Metadata = { title: "Workspace · Sahay", robots: { index: false } };

export default async function Page({ searchParams }: { searchParams: Promise<Record<string, string | string[] | undefined>> }) {
  const { view, auth_error: failed } = await searchParams;
  return <Workspace view={typeof view === "string" ? view : undefined} failed={!!failed} />;
}
