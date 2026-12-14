import Clover from "./Clover";
import s from "./landing.module.css";

/** CSS-built phone showing a short Sahay conversation. Decorative; the copy beside it says the same. */
export default function Phone() {
  return (
    <div className={s.phone} aria-hidden="true">
      <div className={s.phoneScreen}>
        <div className={s.statusBar}>
          <span>9:41</span>
          <span className={s.island} />
          <span className={s.statusIcons}>
            <i />
            <i />
            <i />
          </span>
        </div>
        <div className={s.appBar}>
          <span className={s.appBack}>
            <svg width="14" height="14" viewBox="0 0 14 14">
              <path d="M9 2 4 7l5 5" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" />
            </svg>
          </span>
          <span className={s.appName}>Sahay</span>
          <span className={s.appIcon}>
            <svg width="18" height="18" viewBox="0 0 18 18">
              <circle cx="8" cy="8" r="5.2" fill="none" stroke="currentColor" strokeWidth="1.6" />
              <path d="m12 12 3.5 3.5" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" />
            </svg>
          </span>
          <span className={s.appIcon}>
            <Clover size={18} />
          </span>
        </div>
        <div className={s.phoneChat}>
          <p className={s.pYou}>
            What medicines is Amma taking?
            <span className={s.pAvOlive}>
              <Clover size={16} />
            </span>
          </p>
          <p className={s.pSahay}>
            <span className={s.pAvOrange}>
              <Clover size={16} />
            </span>
            <span>
              Open Health to see the medicines in Amma&apos;s shared record, including the ingredients and prescribers.
              <span className={s.pChips}>
                <b>Family health record</b>
              </span>
            </span>
          </p>
          <p className={s.pYou}>
            I’ll bring the list to her appointment.
            <span className={s.pAvOlive}>
              <Clover size={16} />
            </span>
          </p>
        </div>
      </div>
    </div>
  );
}
