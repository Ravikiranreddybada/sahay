# ADR-0025: Clients bring their own API keys and report templates

**Status.** Accepted, 2026-12-24. Built on 2026-12-25, not deployed. Plan: [phase G](../10-production-plan/phase-g-client-platform.md).
**Context.** Healthcare clients want answers from their own AI provider and their own healthcare systems, and reports in
their own format. The public demo must work with no keys. Today the server has one AI provider, one medicine source and
one fixed visit brief, and the demo console has no login.
**Decision.** Two modes. Demo uses defaults and never accepts a secret. Live stores encrypted connections for each
organisation, chosen from a fixed provider list, and only after staff accounts and row-level security exist. Provider,
breakers, limits and cache are kept per connection. Reports are built from section blocks in code; a client picks and
orders them.
**Alternatives considered.**

| Option | Used? | Reason |
|---|---|---|
| Let demo visitors paste a key | no | The console has no login; people would put real secrets in a public page |
| Fall back to Sahay's key when a client's key fails | no | Sends patient data to a provider the client did not choose |
| Any web address as a connector | no | Opens the server to attacks on private networks; a fixed list can be tested |
| Client-written prompts or report code | no | Could remove safety text; see ADR-0024 |
| One deployment for each client | later | Right for a large hospital group, too costly for the first clients |
| Create PDF files on the server | later | The demo API has 512 MB; the browser can print to PDF |

**Consequences.** + The demo stays simple and safe. + One client's bad key cannot affect another. − Live mode needs
accounts and database work before the first key. − Each new provider needs an adapter, a licence check and tests.
