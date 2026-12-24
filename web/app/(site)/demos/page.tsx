import type { Metadata } from "next";
import { DemoHub } from "@/components/site/DemoHub";
import { Action, Closing, PageHead } from "@/components/site/parts";
import s from "@/components/site/site.module.css";

export const metadata: Metadata = { title: "Demo hub · Sahay", description: "Six healthcare tasks that run in the real assistant." };

export default function Page() {
  return (
    <>
      <PageHead title="Six tasks, ready to run" actions={<Action href="/demo" quiet>Start with an empty chat</Action>}>
        Each one sends its first message to the real assistant. Then you take over.
      </PageHead>
      <div className={s.section} style={{ paddingTop: 0 }}><div className={s.in}><DemoHub /></div></div>
      <Closing title="Now set it up your way" text="Open the console, change the colour, switch an agent off, and ask again." link={{ href: "/console", label: "Open the console" }} />
    </>
  );
}
