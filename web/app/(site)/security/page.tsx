import type { Metadata } from "next";
import { Closing, PageHead, Rows, Section } from "@/components/site/parts";

export const metadata: Metadata = { title: "Security and safety · Sahay", description: "The safety and privacy rules in Sahay, and what is still missing." };

export default function Page() {
  return (
    <>
      <PageHead title="Rules that no setting can switch off">Safety is code with tests, not a sentence in a prompt.</PageHead>
      <Section id="care" title="Care safety" tint="mint">
        <Rows items={[
          { title: "Emergencies first", text: "Fixed rules check every message first. A match gives emergency guidance and 112. If none matches, a model check can add an emergency, never remove one. If that check fails, the reply still shows 112 and Tele-MANAS 14416." },
          { title: "Sources or silence", text: "A second step compares the answer with its records and documents. If it cannot support the answer, it says so." },
          { title: "Medicine facts from a table", text: "Interactions come from a small curated table. The model only explains them. The table is not a clinical reference." },
          { title: "No diagnosis, no dose", text: "Personal medical advice goes to a doctor." },
        ]} />
      </Section>
      <Section id="data" title="Data safety">
        <Rows items={[
          { title: "Who is asking", text: "The patient and the organisation come from the signed session. A message cannot change them." },
          { title: "A yes before a change", text: "Every change shows what will happen and waits. It runs once." },
          { title: "Private data hidden", text: "Phone numbers, identity numbers and similar data are removed before the model and the logs." },
          { title: "Family access", text: "A family member needs consent. It has a scope and an end date, and it can be withdrawn." },
          { title: "Your data", text: "A person can download and erase their own data in the family app." },
        ]} />
      </Section>
      <Section id="attack" title="Attacks we test" tint="butter">
        <Rows items={[
          { title: "Prompt injection", text: "Rules score each message. Documents and tool results are treated as data, not as orders." },
          { title: "Reading somebody else", text: "Tests ask for other people's orders and other organisations' records." },
          { title: "Too many requests", text: "Limits for each person and each address." },
        ]} />
      </Section>
      <Section id="missing" title="What is missing" lead="We list this so that nobody has to guess.">
        <Rows items={[
          { title: "No certificate", text: "Sahay has no HIPAA, ISO 27001 or SOC 2 assessment." },
          { title: "No clinical validation", text: "No clinician has reviewed the rules or the content." },
          { title: "No staffed desk", text: "The demo stores a care request. Nobody answers it." },
          { title: "No staff accounts", text: "The demo console is open, because each visitor sees only a private copy." },
        ]} />
      </Section>
      <Closing />
    </>
  );
}
