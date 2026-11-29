# Phase 4 browser evidence

Local production-mode browser run, Chromium 159.0.8154.6 / Playwright 1.65.1:

- Confirmation write and emergency path: `5 passed (10.0s)` across the full FE-3/FE-4/FE-5 browser suite after the backend app factory/router extraction. The write was confirmed against the isolated local SQLite demo database.
- Accessibility and keyboard rerun: `2 passed (7.8s)`.
- Axe: 0 violations at 375px, 768px, and 1440px; in particular, 0 serious or critical violations.
- Layout: no horizontal overflow at those three widths.
- Keyboard: from the message field, Tab reaches the enabled Send button in the expected control sequence.
- Console: the FE-3 tests assert no browser console or page errors on the confirmation and emergency journeys.

Screenshots are masked over the signed-in user and family note. There is no committed visual baseline, so pixel-level visual regression is **INCONCLUSIVE**. Core Web Vitals and screen-reader behavior were not measured.

Axe output is in `axe-report.json`; masked breakpoint captures are `visual-375.png`, `visual-768.png`, and `visual-1440.png`.
