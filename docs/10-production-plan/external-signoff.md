# Consolidated external signoff

Engineering proceeds with conservative defaults for every item previously gated
by a human decision. One external review remains before a public healthcare
launch. It covers clinical accuracy, DPDP/legal wording, regulatory claims,
licensed datasets, paid AWS choices, WhatsApp templates, and runtime evidence.

This review is deferred ([deferred.md](deferred.md)) and blocks no build phase.
Until it is signed, tracker items are `BUILT` at most; they must not claim
clinical, legal, production, or runtime approval.

Default implementation decisions:

- Family consent uses an OTP sent to the family member's verified phone, with a
  revocable receipt and append-only audit record.
- Public authoritative datasets are used where licences permit. Unknown drug
  interactions and uncovered clinical cases fail closed to professional review.
- Retention is disabled by default and configurable per store. Development
  defaults are documented, not represented as legal requirements.
- The unused cold trace archive is removed until an operated archive is funded.
- WhatsApp ownership uses OTP verification; proactive messages require approved
  templates and stay disabled until configured.
- Product wording remains informational and avoids diagnosis or treatment claims.
- Paid infrastructure defaults to optional/off. pgvector plus PostgreSQL FTS is
  the default retrieval engine.
- Direct identifiers are minimized before any remote model call.

## Signoff

Status: PENDING

Reviewer(s):

Date:

Evidence or approval links:
