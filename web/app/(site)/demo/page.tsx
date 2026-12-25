import type { Metadata } from "next";
import { DemoStudio } from "@/components/site/DemoStudio";
import { Walk } from "@/components/site/Walk";
import s from "@/components/site/demo.module.css";

export const metadata: Metadata = { title: "Live demo · Sahay", description: "Talk to the assistant of four demo organisations. No login." };

const MAX_QUESTION = 300;
const one = (v: string | string[] | undefined) => (Array.isArray(v) ? v[0] : v);

export default async function Page({ searchParams }: { searchParams: Promise<Record<string, string | string[] | undefined>> }) {
  const query = await searchParams;
  const org = one(query.org), question = one(query.q)?.slice(0, MAX_QUESTION);
  return (
    <>
      <div className={s.top}><h1>Talk to Sahay</h1><p>This is the real assistant with synthetic records. You do not need a login.</p></div>
      <div className={s.walk}><Walk org={org ?? ""} at={one(query.walk)} /></div>
      <DemoStudio key={`${org}|${question}`} orgId={org} question={question} />
    </>
  );
}
