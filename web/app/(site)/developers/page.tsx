import type { Metadata } from "next";
import Link from "next/link";
import { Action, Closing, PageHead, Rows, Section } from "@/components/site/parts";
import s from "@/components/site/site.module.css";

export const metadata: Metadata = { title: "Developers · Sahay", description: "Use the Sahay organisation API and run the project yourself." };

const REPO = "https://github.com/Ravikiranreddybada/sahay";
const SESSION = `API=https://sahay-api-ki2z.onrender.com/v1

# 1. A demo session inside one organisation
TOKEN=$(curl -s $API/auth/dev-login \\
  -H 'content-type: application/json' \\
  -d '{"persona":"U1001","org":"sunrise"}' | jq -r .token)

# 2. Read the notice, then accept it
VERSION=$(curl -s $API/me/disclaimer \\
  -H "authorization: Bearer $TOKEN" | jq -r .version)
curl -s $API/me/disclaimer -H "authorization: Bearer $TOKEN" \\
  -H 'content-type: application/json' \\
  -d "{\\"version\\":\\"$VERSION\\"}"

# 3. Ask
curl -s $API/chat -H "authorization: Bearer $TOKEN" \\
  -H 'content-type: application/json' \\
  -d '{"message":"What are the visiting hours?","thread_id":"t1"}'`;
const RUN = `git clone ${REPO}
cd sahay
docker compose up --build`;

export default function Page() {
  return (
    <>
      <PageHead title="Read the code. Call the API." actions={<><Action href={REPO}>Open the repository</Action><Action href={`${REPO}/blob/main/docs/11-platform/api.md`} quiet>API document</Action></>}>
        The demo API is public. It uses synthetic data and it has request limits.
      </PageHead>
      <Section id="call" title="Ask a question from a terminal" tint="mint">
        <div className={s.split}>
          <div>
            <p>The session holds the organisation, so later calls do not name it.</p>
            <p>A change returns <code>needs_confirmation</code>. Send the answer to <code>/chat/confirm</code>.</p>
            <p>The first call can take a minute while the free server starts.</p>
          </div>
          <pre className={s.code} tabIndex={0} aria-label="Example commands"><code>{SESSION}</code></pre>
        </div>
      </Section>
      <Section id="stack" title="The stack">
        <Rows items={[
          { title: "Agent", text: "Python, FastAPI, LangGraph and five MCP servers" },
          { title: "Search", text: "BM25 and vectors, joined with reciprocal rank fusion" },
          { title: "Web", text: "Next.js and React, with plain CSS and a strict content policy" },
          { title: "Checks", text: "Unit, API and browser tests, and answer tests in CI", side: <Link href="/metrics">Test results</Link> },
        ]} />
      </Section>
      <Section id="run" title="Run it yourself" tint="butter">
        <div className={s.split}>
          <p>Without a model key, the offline engine answers. No data leaves your computer.</p>
          <pre className={s.code} tabIndex={0} aria-label="Commands to run Sahay"><code>{RUN}</code></pre>
        </div>
      </Section>
      <Closing />
    </>
  );
}
