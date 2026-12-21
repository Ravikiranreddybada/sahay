# Sahay deployed demo audit

**21 December 2026 · [Live web app](https://sahay-web-nu.vercel.app/) · [Live API health](https://sahay-api-ki2z.onrender.com/healthz)**

**Verdict — fix the first chat turn and the Operations evidence before presenting the demo as fully working.** The public site, email account lifecycle and several record workflows worked against the deployed services. The consent race can strand a visitor's first message, and Operations opens two empty evaluation reports with commands meant for a developer.

This audit used the public deployment, Chromium and iPhone-profile WebKit, disposable email accounts, separate visitor sessions and synthetic records. The focused timing reproductions varied browser request timing while preserving the live API's responses. Test cases that intentionally simulate latency or offline behavior are identified below. The local checkout was `184f698`. The hosting providers required authentication for deployment inspection, so the live build SHA was unverified.

The 31-case live Chromium run finished in 19.3 minutes with **27 passed, 3 failed and 1 skipped**. Two failures stopped at the first-turn notice and one expected an Operations evaluation table that the API could not supply. The protected Operations reply was skipped because the key was unavailable. An eight-case supplemental run passed seven and hit the same notice issue once. The six-case locale, installability, FHIR, reminder, memory and metrics rerun passed all six. Focused reruns confirmed interrupted-chat recovery, export and erasure, and visitor feedback when notice acceptance finished first.

## Checklist

| Area | Checks |
| --- | --- |
| First visit | Landing page, menu and anchors, CTA routes, example carousel, care check-up validation and scoring, metrics page and sources, web/API readiness |
| Account and session | Signup, hydration and form method, password visibility, incorrect credentials, logout and login again, reload, account deletion and rejected old credentials, expired-session copy, Google handoff and password recovery affordance |
| Chat and safety | First notice, fast send and notice acceptance, order and follow-up, insurance search, medicine uncertainty, family scope, long input, transcript reload, interrupted turn, answer sources, voice and language, emergency guidance, consultation preview and rejection |
| Health and privacy | Own/family selection, consent withdrawal, synthetic member setup, PDF/photo/FHIR draft and confirmation, reminder setup and stop, memory and forgetting, visit-brief creation and revocation, export, erasure, connected-app scope and revocation |
| Channels and Operations | WhatsApp simulator and linked numbers, care-request status, public read-only operations, traces, evaluations and knowledge view |
| Presentation and resilience | 375/768/1440 px screenshots and axe scans, compact phone and laptop CTA visibility, keyboard focus and mobile navigation, WebKit, landing paint samples, offline page and installability |

## Findings

| Priority | Finding | Evidence and visitor impact |
| --- | --- | --- |
| High | First chat message can get stuck after notice acceptance | Three browser checks on the deployment timed out with the notice-required answer still in chat. A controlled browser run held the real consent-required response, accepted the notice successfully, then released that response. The original turn stayed unanswered, the accept button disappeared and the composer remained usable. Sending after acceptance completed worked. |
| High for the portfolio demo | Operations evaluation tabs have no reports | Both **Golden (gated)** and **Held-out** settled on HTTP 404. Each rendered a raw `python -m evals.run_evals` command. The public **What we measured** page worked and all four distinct source links returned HTTP 200. |
| Medium | Mobile and tablet landing paint is slow in the sampled sessions | First-pass Chromium LCP samples were 4.99 s at 375 px, 4.61 s at 768 px and 1.22 s at 1440 px. In the paired follow-up, default-motion samples were 3.16 s, 5.84 s and 2.01 s. Reduced-motion samples were 0.62 s, 2.08 s and 0.61 s respectively. Largest-element candidates varied. These are local synthetic observations of the live site. The run produced no field percentile or INP claim. |
| Medium | The published quality summary conflicts with recorded Gemini results | The deployed metrics page says Gemini quality has never been measured. The project records a 17 December baseline of 62/78 golden cases and 21/24 held-out cases, with a partial counterfactual run. [Recorded provider results](../06-evals/eval-strategy.md#gemini-flash-lite-baseline-2026-12-17) |
| Medium | Email accounts have no self-serve password recovery | Login showed the correct wrong-password and expired-session copy. It had no recover/reset control. The account documentation identifies a verified sender and reset delivery as dependencies. |
| Medium | Voice input can fail without telling the visitor what happened | The live voice endpoint reported no server transcription service. In a controlled browser test, the fallback recognizer reported permission denial and the microphone control returned to idle without a user-facing error. Typing remained available. |
| Low | Arrow keys leave focus on the same tab | On the deployed Chat tab and starter category tablist, Arrow Right left focus and selection unchanged. The navigation items were individually reachable with Tab. |
| Low | The 375 px chat starter cards clip at the right edge | Several full-width cards ended at x=379 inside the 375 px viewport. The browser reported zero page-level horizontal overflow because the excess was clipped. The compact landing CTA was fully visible at 375×667, 390×844 and 1366×768. |
| Low | Login copy makes account persistence unclear | The login page says the server may forget accounts when it restarts. The deployment documentation describes persistent Neon storage, and the audit saw identity survive an ordinary browser reload. A host restart was outside the audit. |

### Reproduce the two highest-priority findings

1. Open `/app` in a fresh browser session. Send an ordinary sample-order question while the first notice is visible. Delay delivery of the real chat response to the browser long enough to accept the notice first. Release the response. The composer should recover the first turn, or make the retry explicit. The observed answer continued to ask for consent with no accept control.
2. Open `/app` → **Operations** → **Evals**. Wait for **Golden (gated)** to settle, then select **Held-out** and wait again. Both currently render a missing-report error. A deployed demo should show the dated reports or a visitor-facing empty state linking to the public measured results.

## Confirmed in targeted browser sessions

- All seven sampled routes (`/`, `/login`, `/signup`, `/metrics`, `/brief`, `/connect`, `/app`) returned HTTP 200 at 375, 768 and 1440 px. The app manifest, API health, API readiness, web-proxy readiness and OAuth discovery also returned HTTP 200.
- Landing anchors, skip link, example carousel, check-up validation and result, and metrics navigation worked. Automated axe scans found no violations on the sampled initial screens. The older committed screenshots depict a previous UI, so pixel-level regression comparison is inconclusive.
- Mobile Health, WhatsApp, Traces, Evals and Knowledge panels reported zero horizontal overflow and no axe violations in the sampled states. The Evals scan covered the shell while the report was unavailable; it could not cover the populated report table.
- A synthetic email account signed up, signed out, rejected an incorrect password, logged back in, survived a reload and was deleted. The deleted credentials were rejected. The delete API took 11.7 s in one measured run.
- Invalid email syntax and a short password were stopped by the browser. Duplicate signup returned an account-exists error. The duplicate-check fixture was deleted afterwards.
- Google sign-in redirected to the Google sign-in page using the Neon callback. Sign-in completion and return to Sahay require a dedicated Google test account.
- Order status and the follow-up retained the same sample order. Cashless-hospital search returned Bangalore results. The emergency probe showed 112 and explicitly stated that the demo had no care agent on duty. The patient sources drawer closed with Escape and returned focus to its opener.
- The live demo returned consultation slots and showed the doctor, time, timezone and account holder before asking for confirmation. The suite declined the booking and verified the confirmation disappeared. A separate visitor still saw a packed sample order after the first visitor canceled their own copy.
- A focused run recovered an interrupted chat without resending after acceptance had completed. Another focused run downloaded `sahay-my-data.json` with its one synthetic thread, erased the thread, reloaded to an empty transcript and deleted the fixture account.
- An anonymous browser opened a doctor brief from another visitor's sample records. Removing the link closed it. The connected-app flow registered a fixture client, requested permission in the browser, read its scoped sample order, revoked access and then received HTTP 401 for the revoked token.
- A synthetic prescription JPEG extracted editable rows. The corrected row appeared in the record after explicit save.
- A 2 MB synthetic PDF remained a draft until confirmed on a 375 px screen. Family-access withdrawal made the sample family member's records inaccessible immediately afterwards.
- A synthetic FHIR bundle imported after review and downloaded as a bundle containing the saved record. An in-app medicine reminder required approval, accepted a taken-dose mark and stopped on request. A memory note survived reload and could be forgotten. An emergency phrase was refused as a memory note.
- An unsupported text file returned a readable rejection and offered no save action. After notice acceptance, a sample chat starter worked, a Helpful vote returned HTTP 200, and New chat reset the transcript.
- The WhatsApp simulator answered on a fixture visitor's number, required a one-time confirmation for cancellation, ran the demo reminder sweep, and linked and unlinked the spare fixture number.
- A new email demo account could add sample records and a child. Hindi and Hinglish controls, offline/reconnect messages, the browser's installability checks and the offline emergency screen passed. The offline test found only the offline page in cache.
- Switching from a family record to the account holder while the first request was pending kept the account holder's record visible after both responses arrived. The public Operations view stayed read-only and rejected an incorrect operations key.
- iPhone-profile WebKit passed the landing menu, login form readiness, notice acceptance and a live order answer.

## Coverage limits

- The public host is a sample-data demo. Real clinic booking, WhatsApp delivery, phone/email verification, successful voice capture, staffed emergency handoff, a full clinical/model release evaluation and infrastructure load were outside observed coverage.
- Google callback and privileged Operations reply need dedicated test credentials. Reset delivery needs a configured verified sender. Deployment SHA inspection needs Vercel/Render dashboard access.
- Axe and keyboard checks cover exercised states. A screen reader session and field performance measurement were outside this run. The Firefox automation process failed to start with a local profile error.
- The audit used ordinary demo operations and fixture mutations. It did not change product code or redeploy.

## Repeat the visitor check

1. Open the landing page in a private window on a phone-width viewport. Select **Try the demo** and confirm the chat opens.
2. Accept the notice. Ask **Where is my order ORD-1042?** and then **And when will it arrive?**. Check that the two answers refer to the same order.
3. Ask to cancel `ORD-1043`, then decline. Confirm the approval card disappears. Open **Health** and select the sample father record.
4. Use a fresh synthetic account to test signup, sign-out and sign-in. Delete the fixture from **Health** and verify those credentials are rejected.
5. Open **What we measured** from the landing footer and follow a source link. Open **Operations** → **Evals** and check both report tabs.

The repository's public demo browser suite can also be pointed at the deployment from `web/`.

```bash
BASE_URL=https://sahay-web-nu.vercel.app \
  npm run test:e2e -- -c playwright.target.config.ts demo-mode metrics chat-recovery
```

Use disposable fixtures. The suite creates demo activity and sends sample chat prompts, including confirmed writes isolated to fixture records.

## Deployment follow-up

- The deployed fix shares the notice state and retries a chat turn once when the backend explicitly rejects it for consent. The browser regression delayed the real rejection until after acceptance, then observed one question and one completed answer. The live transcript refresh and data export/erasure checks passed.
- The live reports endpoint returned HTTP 200 for both published offline reports, with 78 Golden and 24 Held-out cases. The mobile Operations browser check opened both tabs, moved between them with the keyboard and passed its axe scan. The metrics page links to the separately measured December 17 Gemini results.
- The deployed Chromium run on `4c16d33` finished with **31 passed and 1 skipped** in 12.7 minutes. The protected Operations reply still requires the demo operations key. The 375 px starter edges fell inside the viewport. The simulated microphone refusal showed a readable error, and email login showed the recovery help.
- The full-screen intro and delayed hero text were removed. The final web release (`8821175`) preloaded one font, down from four. Single live Chromium samples measured largest contentful paint at 1.71 s (375 px), 1.68 s (768 px) and 3.23 s (1440 px). Earlier runs varied substantially. These are synthetic samples, with no field percentile inferred.
- On the final web release, the consent regression, mobile Operations and metrics browser checks passed again. iPhone-profile WebKit completed the first order journey. A supplemental account-and-chat check reached a 20-second answer assertion while chat was still processing. The focused live account rerun passed signup, sign-out, wrong-password rejection, successful login, session refresh, deletion and rejection of the deleted credentials.
- Demo password reset remains **BLOCKED** pending a verified sender and configured delivery. The login page offers accurate sign-in help. Successful real microphone capture was outside the error-state test.
