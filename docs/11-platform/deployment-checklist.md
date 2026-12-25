# Deployment checklist

Written 2026-12-25 from the code, a read-only look at the live database, and the hosts. Nothing here is done unless it is ticked.

Two separate sites. The code refuses to run both in one place.

| | Part A: public demo | Part B: client workspace |
|---|---|---|
| Web | `sahay-web-nu.vercel.app` (exists) | a new Vercel project |
| API | `sahay-api` on Render (exists) | a new API and a new worker |
| Database | the current Neon project | a **new** Neon project |
| Shows | four organisations, booking, console, reports | staff, Slack, Gmail, Calendar, e-mail, website chat, webhooks |

## Part A: update the public demo
- [ ] 0. Join the two lines of work. Six commits are only on the local `feat/platform-b2b` (glass interface, search, control sizes, tests and the
      `semver` security update). They are not in pull request 3 and conflict with it in six files of the console and workspace. Fix the
      conflicts, then run all tests and use the pages in a browser again.
- [ ] 1. Push the joined work to pull request 3. Wait for a green CI run.
- [ ] 2. Make a Neon backup branch of the demo database.
- [ ] 3. Run the migrations **before** the merge. Live is at `028`; `029` to `035` are new. They only add things, so the old code still works.
      `cd backend && SAHAY_ENV=demo ../.venv/bin/python -m sahay.channels.migrate_outbox`
- [ ] 4. Check that `GEMINI_API_KEY` is set on Render. Decide on a paid key: the free plan allowed about 4 questions a minute.
- [ ] 5. Merge to `main`. Render and Vercel deploy from `main`. Check that both show the new commit.
- [ ] 6. Check the live site: `/readyz`, one question for each organisation, one booking with a yes, chest pain gives 112, `/console`, one report.

No new setting is required. The organisation documents are inside the code image, and each visitor's data is made at sign-in, so there is no
new data set to load. Never run `sahay.store.lock` on this database. Do not set `SAHAY_PLATFORM_LIVE` here.

If it fails: roll back to the last deploy in Render and in Vercel. The new tables can stay.

## Part B: put the client workspace online
### Accounts and services
- [ ] 1. API and worker hosting. The worker sends e-mail and runs schedules. It must run all the time, so it needs a paid plan.
- [ ] 2. New Neon project. Never the demo database.
- [ ] 3. New Redis with a `rediss://` address.
- [ ] 4. A sign-in provider (OIDC). The e-mail-only sign-in used on a laptop checks nothing and is blocked online. The provider's access token
      must hold `sub`, `jti`, `email` and `email_verified: true`, or invitations are refused.
- [ ] 5. New Vercel project from the same repository, Root Directory `web`.
- [ ] 6. In Resend, check that the sender domain shows "Verified". Its DNS records exist.

### Database, in this order
- [ ] 7. As the owner role: `CREATE EXTENSION vector`.
- [ ] 8. Make the app role with SQL, without SUPERUSER and BYPASSRLS. The Neon owner role has BYPASSRLS, and the API refuses to start with it.
- [ ] 9. As the app role: run the migrations, then `SAHAY_PLATFORM_LIVE=true python -m sahay.store.lock`.

### API and worker settings (same values for both)
| Setting | Value |
|---|---|
| `SAHAY_ENV` | `prod` |
| `SAHAY_PLATFORM_LIVE` | `true` |
| `SAHAY_DEV_LOGIN` | `false` |
| `SAHAY_DATABASE_URL`, `SAHAY_REDIS_URL` | the new ones |
| `SAHAY_AUTH_SECRET`, `SAHAY_CONNECTION_KEYS`, `SAHAY_OUTBOX_ENCRYPTION_KEY`, `SAHAY_WHATSAPP_VERIFY_TOKEN` | new, and all different |
| `SAHAY_OIDC_ISSUER`, `SAHAY_OIDC_AUDIENCE` | from the sign-in provider |
| `SAHAY_CORS_ORIGINS`, `SAHAY_WEB_PUBLIC_URL` | the new web address |
| `SAHAY_LLM_PROVIDER` | `offline` (each client adds its own AI key in Connections) |
| `SAHAY_EMAIL_API_KEY`, `SAHAY_EMAIL_FROM` | Resend key, and a sender on the verified domain |

Do not set `SAHAY_OPS_KEY` or `SAHAY_MCP_PUBLIC_URL`; the API then refuses to start. Keep a second safe copy of `SAHAY_CONNECTION_KEYS`.
Worker command: `python -m sahay.channels.run_worker`.

### Web settings
`BACKEND_URL`, `NEXT_PUBLIC_PLATFORM_LIVE=true`, `NEXT_PUBLIC_DEMO_AUTH=false`, `OIDC_ISSUER`, `OIDC_CLIENT_ID`, `OIDC_CLIENT_SECRET`,
`OIDC_API_AUDIENCE`, `OIDC_STATE_SECRET`, `OIDC_REDIRECT_URI` (`https://<web address>/auth/callback`).

### Slack and Google
- [ ] 10. Add `https://<web address>/connected` as a redirect address in the Slack app and the Google OAuth client.
- [ ] 11. Slack: an internal app with MCP on, and the scopes in `backend/sahay/connections/apps.py`.
- [ ] 12. Google: switch on the Gmail and Calendar MCP services, and add yourself as a test user. Other people's mail needs a Google review.
- [ ] 13. The Slack and Google keys go in the **Connections** page, not in the host settings.

### First client and check
- [ ] 14. `python -m sahay.tenancy.create_org --name … --kind hospital --city … --owner-email … --owner-name …`. It prints a link that works once.
- [ ] 15. Join, connect Gemini, Slack, Gmail and Calendar, then sign in under **Apps**.
- [ ] 16. Check: an invitation by e-mail, a report link, a webhook test, the website chat, one read and one approved send in each app.

Use made-up patients only. Real patients need the legal and clinical steps in [go-live-risks](go-live-risks.md).
