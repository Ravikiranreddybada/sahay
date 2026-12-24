# 11 · Platform

Sahay runs one assistant engine for four fictional healthcare organisations. Each one has its own agents,
documents, doctors, colours and console. This folder explains how.

> The organisations are invented. Patients are synthetic. Bookings, claims and refills change demo records only.

| Document | What it answers |
|---|---|
| [multi-tenancy.md](multi-tenancy.md) | How one engine serves many organisations and keeps their data apart |
| [agents.md](agents.md) | Which agents exist, which tools they own, what they may never do |
| [feature-status.md](feature-status.md) | What works today and what is only planned |
| [datasets-and-evals.md](datasets-and-evals.md) | Which data is used, its licence, and how answers are tested |
| [scalability.md](scalability.md) | What limits the free demo and what changes at each size |
| [design-system.md](design-system.md) | Colours, type, motion and rules for the website |
| [api.md](api.md) | The organisation API, with examples |
| [Phase G plan](../10-production-plan/phase-g-client-platform.md) | What comes next: client API keys, report templates, real clients. Not built |

Background: [reference study](../01-research/hyro-referralstack-study.md) ·
[ADR-0024](../05-decisions/ADR-0024-multi-tenant-platform.md)
