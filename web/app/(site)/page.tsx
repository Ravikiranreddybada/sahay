import type { Metadata } from "next";
import Link from "next/link";
import { Engine } from "@/components/site/Engine";
import { Faq } from "@/components/site/Faq";
import { HeroChat } from "@/components/site/HeroChat";
import { OrgTabs } from "@/components/site/OrgTabs";
import { Action, Closing, Rows, Section } from "@/components/site/parts";
import { AGENT_PAGES } from "@/lib/site";
import { AGENTS, demoLink } from "@/lib/orgs";
import s from "@/components/site/home.module.css";
import shared from "@/components/site/site.module.css";

export const metadata: Metadata = {
  title: "Sahay · The agentic healthcare platform",
  description: "One assistant engine for hospitals, clinics, laboratories and insurers. Try four demo organisations without a login.",
};

const STEPS = [
  ["The person asks", "The assistant finds the task and the specialty."],
  ["It reads the real record", "Open times come from the appointment book, never from the model."],
  ["It asks before it acts", "The doctor, the time and the fee are shown. Nothing is booked yet."],
  ["The person says yes", "The time is held for one person. A repeated request does not book twice."],
  ["The visit can change", "The same chat moves or cancels it, with the same question first."],
];
const QUESTIONS = [
  { q: "Do I need a login to try it?", a: <p>No. The live demo opens without an account. Each visitor gets a private copy of the demo records.</p> },
  { q: "Are the patients real?", a: <p>No. Every organisation is invented and every patient is synthetic. Do not enter real health details in the demo.</p> },
  { q: "What happens in an emergency?", a: <p>Fixed rules look for an emergency first. When one matches, the person is sent to 112 at once. When none matches, a model check can still add an emergency. It can never remove one. <Link href="/security">Read the safety rules</Link>.</p> },
  { q: "Can it book or cancel without asking?", a: <p>No. It shows what it will change and waits for a yes. A repeated request does not book twice.</p> },
  { q: "Is it a medical device?", a: <p>No. Sahay does not diagnose, and no clinician has approved its content. <Link href="/metrics">Read the results</Link>.</p> },
  { q: "Which model does it use?", a: <p>The adapter is replaceable. A client can connect its own model, and the fixed answer engine works without one. <Link href="/integrations">See the integrations</Link>.</p> },
];
const HOME_AGENTS = ["appointments", "medicines", "reports", "billing", "journeys", "handoff"];

export default function Home() {
  return (
    <>
      <section className={s.hero} aria-labelledby="hero">
        <div>
          <p className={s.kicker}>The agentic healthcare platform</p>
          <h1 id="hero"><span>Intelligent healthcare.</span> Built around your organisation.</h1>
          <p className={s.lead}>One assistant engine for hospitals, clinics, laboratories and insurers. It answers from your documents, works with your records, and asks before it changes anything.</p>
          <div className={shared.actions}><Action href="/demo">Explore live demo</Action><Action href="/platform" quiet>Explore platform</Action></div>
          <p className={s.small}>No login. Invented organisations and synthetic patients.</p>
        </div>
        <HeroChat />
      </section>

      <Section id="orgs" title="One engine. Four very different front desks." lead="Each organisation has its own agents, documents, doctors and colour. Choose one to see how it is set up." tint="mint">
        <OrgTabs />
      </Section>

      <section className={shared.section} aria-labelledby="story" data-reveal>
        <div className={shared.in}>
          <div className={s.story}>
            <div className={s.storyHead}>
              <h2 id="story">From a question to a booked visit</h2>
              <p>This is what happens when somebody types “Find a cardiologist”.</p>
              <Action href={demoLink("sunrise", "Find a cardiologist")}>Book one now</Action>
            </div>
            <ol className={s.steps}>{STEPS.map(([title, text]) => <li key={title}><h3>{title}</h3><p>{text}</p></li>)}</ol>
          </div>
        </div>
      </section>

      <Section id="agents" title="One assistant, separate permissions" lead="We call each permission scope an agent: a small set of tools with clear limits. Switch one off and its tools are refused, even if the model asks." tint="butter">
        <Rows items={AGENT_PAGES.filter((a) => HOME_AGENTS.includes(a.id)).map((a) => ({
          title: AGENTS.find((x) => x.id === a.id)!.name, text: `${a.does.join(". ")}.`, side: <Link href={demoLink(a.org, a.ask)}>Try “{a.ask}”</Link>,
        }))} />
      </Section>

      <Section id="engine" title="See which steps run" lead="These are the real steps of the engine. Choose a kind of message.">
        <Engine />
      </Section>

      <section className={`${shared.section} ${shared.deep}`} aria-labelledby="safety" data-reveal>
        <div className={`${shared.in} ${s.safety}`}>
          <div className={s.alarm}>
            <p>“My father has chest pain and can&apos;t breathe”</p>
            <p>The assistant sends the person to emergency number 112 at once.</p>
            <p>A fixed rule matches this message, so there is no model to wait for. <Link href="/security">Read the safety rules</Link></p>
          </div>
          <div>
            <h2 id="safety">Careful by design</h2>
            <ul className={s.rules}>
              <li><b>It shows its source</b><span>If it finds no source, it says that it does not know.</span></li>
              <li><b>It asks before a change</b><span>Bookings, cancellations and refill requests need a yes.</span></li>
              <li><b>It does not diagnose</b><span>Questions about a dose or a diagnosis go to a doctor.</span></li>
            </ul>
          </div>
        </div>
      </section>

      <Section id="proof" title="What we can prove" lead="We publish what we ran ourselves, including the runs that failed.">
        <Rows items={[
          { title: "62 of 78 test cases", text: "Passed with the hosted Gemini model on 17 December 2026. That is below our own release gate.", side: <Link href="/metrics">See every result</Link> },
          { title: "Four organisations kept apart", text: "Tests check that one organisation cannot read another one's documents, bookings, settings or numbers.", side: <Link href="/architecture">See the design</Link> },
          { title: "No clinical review yet", text: "Sahay is a working portfolio project. No clinician has approved its content, and it has no certificate.", side: <Link href="/platform">See works and planned</Link> },
        ]} />
      </Section>
      <Section id="questions" title="Questions people ask" tint="blush">
        <Faq items={QUESTIONS} />
      </Section>
      <Closing />
    </>
  );
}
