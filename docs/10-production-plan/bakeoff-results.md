# Model bake-off results

TEMPLATE — run `cd backend && ../.venv/bin/python -m evals.bakeoff --candidate <model-id>`
for each candidate. Use `--offline --max-cases 1` only to verify the harness. The
offline smoke run is not evidence for real model quality, cost, or latency.

| Candidate | Pass rate | Emergency recall | Latency p50 (ms) | Latency p95 (ms) | Cost (USD) | Tokens |
|---|---:|---:|---:|---:|---:|---:|
| | | | | | | |

Record per-language emergency recall and counterfactual consistency from the
generated JSON beside measured results. Do not fill numbers until a real model
run has completed.
