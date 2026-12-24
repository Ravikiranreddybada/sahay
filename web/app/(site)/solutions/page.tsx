import type { Metadata } from "next";
import Link from "next/link";
import { Closing, PageHead, Rows, Section } from "@/components/site/parts";
import { demoLink, orgById } from "@/lib/orgs";

export const metadata: Metadata = { title: "Solutions · Sahay", description: "How hospitals, clinics, diagnostic centres and insurers can use Sahay." };

const SOLUTIONS = [
  { org: "sunrise", title: "Hospitals", lead: "Many departments, one place to ask.", jobs: [
    ["Outpatient visits", "Find a doctor by specialty, then book, move or cancel."],
    ["Admission and visiting", "Answers come from the hospital's own rules."],
    ["Reports, claims and refills", "Reads the record and records a request for staff."]] },
  { org: "greenleaf", title: "Clinics", lead: "A small team that cannot always answer the phone.", jobs: [
    ["Same-week visits", "Shows open times and holds one after a yes."],
    ["Child vaccines", "Follows the schedule and can set a reminder."],
    ["Medicine questions", "Lists medicines. A dose question goes to the doctor."]] },
  { org: "bluebell", title: "Diagnostic centres", lead: "The same three questions, every day.", jobs: [
    ["Test preparation", "Says which tests need fasting, with the source."],
    ["Report tracking", "Shows the sample status and the expected date."],
    ["Results over time", "Puts results from two labs in one unit."]] },
  { org: "harborline", title: "Insurers", lead: "Clear answers about a claim.", jobs: [
    ["Claim status", "Shows the approved amount from the claim record."],
    ["Missing documents", "Lists what a reimbursement claim needs."],
    ["Cashless hospitals", "Finds network hospitals by city."]] },
];

export default function Page() {
  return (
    <>
      <PageHead title="Built for the questions you already get">Four kinds of organisation, each with a demo that you can use now. All four are invented.</PageHead>
      {SOLUTIONS.map((x, i) => {
        const org = orgById(x.org);
        return (
          <Section key={x.org} id={x.org} title={x.title} lead={x.lead} tint={i % 2 === 0}>
            <Rows items={x.jobs.map(([title, text], n) => ({ title, text, side: n === 0 ? <Link href={demoLink(org.id)}>Open {org.name}</Link> : undefined }))} />
          </Section>
        );
      })}
      <Closing />
    </>
  );
}
