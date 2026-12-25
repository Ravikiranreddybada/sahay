import { Footer } from "@/components/site/Footer";
import { Header } from "@/components/site/Header";
import { Reveal } from "@/components/site/Reveal";
import { TryPanel } from "@/components/site/TryPanel";
import s from "@/components/site/shell.module.css";

const ROOT = "site";

export default function SiteLayout({ children }: { children: React.ReactNode }) {
  return (
    <div id={ROOT} className={s.root}>
      <a href="#main" className={s.skip}>Skip to content</a>
      <Header />
      <main id="main">{children}</main>
      <Footer />
      <TryPanel />
      <Reveal rootId={ROOT} />
    </div>
  );
}
