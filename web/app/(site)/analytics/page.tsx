import type { Metadata } from "next";
import { AnalyticsDemo } from "@/components/site/AnalyticsDemo";
import { Closing, PageHead, Rows, Section } from "@/components/site/parts";

export const metadata: Metadata = { title: "Analytics · Sahay", description: "See what people ask, how it ended and what it cost." };

export default function Page() {
  return (
    <>
      <PageHead title="See what people ask, and where they get stuck">Start with sample data. Then talk to an assistant and switch to your own chats.</PageHead>
      <Section id="dashboard" title="The dashboard" tint="mint"><AnalyticsDemo /></Section>
      <Section id="meaning" title="What the numbers mean">
        <Rows items={[
          { title: "Answered and checked", text: "The share of all messages that got a real answer which passed the check. “I don't know” and a hand-over do not count. It does not prove that the person was happy." },
          { title: "Checked against sources", text: "Of the real answers only, the share that passed the automatic check. A refusal is not counted here, so refusing everything cannot look good." },
          { title: "Not known", text: "The assistant found no support for an answer and said so. These are the documents to write next." },
          { title: "Model cost", text: "List price for the tokens used. The offline engine costs nothing." },
        ]} />
      </Section>
      <Closing />
    </>
  );
}
