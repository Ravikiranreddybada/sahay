# Security

Sahay is a portfolio project with invented organisations and synthetic patients. Do not enter real health data in the demo.

## Report a problem
Use [private vulnerability reporting](https://github.com/Ravikiranreddybada/sahay/security/advisories/new). Do not open a public issue for a
security problem. Include the steps, the effect and the page or file. There is no paid bounty and no guaranteed answer time.

A message that should get emergency guidance and does not is a safety problem. Report it in the same way.

## In scope
The code in this repository and the public demo. Please do not run load tests or automated scans against the demo.

## What is not there yet
Tenant separation is in the application only (no PostgreSQL row-level security), and no external penetration test was done.
See [the safety design](docs/03-architecture/safety-and-guardrails.md).
