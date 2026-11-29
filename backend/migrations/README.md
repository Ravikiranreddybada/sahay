# Migration numbering

Migration files use a numeric prefix and are applied in ascending numeric order.
Existing gaps are intentionally retained; published migration numbers are never
renumbered or reused.

The production plan has reserved `013` for the append-only access audit
(`013_access_audit.sql`) and `014` for consent grants (`014_consent_grants.sql`).
Those allocations remain reserved until the corresponding work orders add the
files. The gap from `004` through `009` has no allocation in the current plan.

New migrations use a number above the highest existing or reserved number, then
update this document with the allocation.
