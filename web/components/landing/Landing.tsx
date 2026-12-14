import Benefits from "./Benefits";
import CareCheck from "./CareCheck";
import Clover, { Arrow } from "./Clover";
import Effects from "./Effects";
import Intro from "./Intro";
import Nav from "./Nav";
import Phone from "./Phone";
import s from "./landing.module.css";

const ROOT_ID = "sahay-landing";

export default function Landing() {
  return (
    <div id={ROOT_ID} className={s.root}>
      <a href="#main" className={s.skipLink}>
        Skip to content
      </a>
      <Intro />
      <Effects rootId={ROOT_ID} />

      <div className={s.sheet}>
        <Nav />

        <main id="main">
          {/* Hero */}
          <section id="top" className={s.hero} aria-labelledby="hero-title">
            <div className={s.wedge} aria-hidden="true" />
            <div className={s.sphereWrap} aria-hidden="true">
              <div className={s.sphereShadow} />
              <div className={s.sphere} />
            </div>

            <div className={s.heroCopy}>
              <h1 id="hero-title" className={s.heroTitle}>
                <span className={s.heroLine}>Care for</span>
                <span className={s.heroLine}>the whole</span>
                <span className={`${s.heroLine} ${s.heroOlive}`}>
                  <span className={s.circled}>
                    family
                    <svg className={s.ellipse} viewBox="0 0 640 170" preserveAspectRatio="none" aria-hidden="true">
                      <path
                        pathLength={1}
                        d="M548 30C420 6 168 8 66 50 -6 80 14 140 170 156c176 18 404 2 452-58 30-38-24-64-150-72"
                      />
                    </svg>
                  </span>
                </span>
              </h1>
              <p className={s.heroSub}>
                Keep track of family medicines, lab results and visit notes.
                <br className={s.brWide} /> Try it with sample records in the demo.
              </p>
            </div>

            <a href="/app" className={`${s.pill} ${s.pillOutline} ${s.tryDemo}`}>
              Try the demo
            </a>
          </section>

          <Benefits />
          <CareCheck />

          {/* Download */}
          <section id="app" className={`${s.panel} ${s.orangePanel} ${s.rise}`} data-reveal aria-labelledby="app-title">
            <div className={s.phoneCol}>
              <Phone />
            </div>
            <div className={s.appCopy}>
              <h2 id="app-title" className={s.appTitle}>
                Keep Sahay
                <br />
                in your pocket
              </h2>
              <p className={s.appText}>
                Sahay works in your phone&apos;s browser today. Add it to your home screen and it opens like an app.
              </p>
              <div className={s.stores}>
                <a href="/app" className={s.storeCard}>
                  <span className={s.storeName}>Web app</span>
                  <span className={s.storeNote}>Open now</span>
                  <span className={`${s.storeDot} ${s.dotOlive}`} aria-hidden="true">
                    <Arrow />
                  </span>
                </a>
              </div>
            </div>
          </section>
        </main>

        <footer id="safety" className={s.footer}>
          <div className={s.footBrand}>
            <span className={s.footMark}>
              <Clover size={30} />
            </span>
            <span className={s.footName}>Sahay</span>
            <span className={s.footDeva} lang="hi">
              सहाय
            </span>
          </div>
          <p className={s.footSafety}>
            Sahay helps organise care. It does not replace a doctor. In an emergency, call <strong>112</strong>.
          </p>
          <ul className={s.footLinks}>
            <li>
              <a href="/app">Open Sahay</a>
            </li>
            <li>
              <a href="/login">Log in</a>
            </li>
            <li>
              <a href="/metrics">What we measured</a>
            </li>
            <li>
              <a href="#top">Back to top</a>
            </li>
          </ul>
          <p className={s.footSmall}>© 2026 Sahay. You confirm before Sahay adds reviewed records to Health or creates a share link.</p>
        </footer>
      </div>
    </div>
  );
}
