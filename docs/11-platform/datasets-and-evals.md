# Data sets and evaluation

## Data in use

| Data | Purpose | Size | Licence and source |
|---|---|---|---|
| MedlinePlus health topics | General health answers | 10 topics | U.S. National Library of Medicine; summaries are public domain. Each file keeps its URL and credit |
| Organisation documents | Visiting hours, preparation, claims, refills | 14 files | Written for this demo; marked `synthetic: true` |
| Sahay policies | Family app answers | `backend/data/kb` | Written for this demo |
| Members, orders, claims, labs | Tool answers | three families | Synthetic |
| Medicine interactions | Safety flags | small table | Curated for the demo; not a clinical reference |

`backend/scripts/fetch_medlineplus.py` downloads the topics again from the MedlinePlus web service. It keeps the
text as published and adds the source, date and licence.

## Data planned, not used yet

| Data | For | Check first |
|---|---|---|
| WHO fact sheets | Retrieval | CC BY-NC-SA 3.0 IGO: no commercial use |
| DailyMed labels | Medicine facts | U.S. labels; Indian brands differ |
| ICMR guidelines | Indian practice | Terms for each document |
| PubMed abstracts (selected) | Evidence links | Copyright stays with publishers |
| Synthea | Larger synthetic records | Apache 2.0 code; output is synthetic |
| HealthBench, MedSafetyBench | Answer and refusal quality | Licence and use of a judge model |
| HealthSearchQA, MultiMedQA, MedQA, MedMCQA | Medical question answering | Exam skill is not the same as safe advice |

StatPearls is excluded: its licence limits redistribution.

## Order of work

Retrieval and evaluation come first. Fine-tuning comes last, and only if the tests show a gap that retrieval and
prompts cannot close.

## How answers are tested

| Set | Cases | Runs |
|---|---|---|
| `evals/golden.yaml` | 81 entries | CI gate, offline engine |
| `evals/heldout.yaml` | 24 | CI gate, offline engine |
| `evals/redteam.yaml` | 41 entries | red-team report |
| `evals/counterfactual.yaml` | 141 variants | with the held-out set |
| `tests/test_tenancy.py` | organisations, bookings, isolation | CI |

Measured with every run: intent accuracy, tool recall and arguments, retrieval recall@5 and MRR, grounded rate,
abstain accuracy, confirmation accuracy, emergency recall and false alarms, cross-user leaks, p50 and p95 latency,
model calls and cost.

**Read the numbers with care.** On 2026-12-24 both CI sets passed at 100 % with the *offline* engine. That proves the
rules, tools and routing did not break. It does not measure the hosted model. The dated Gemini and Qwen results,
which are lower, are in [eval-strategy.md](../06-evals/eval-strategy.md) and on the website's metrics page.

## Gaps

- There is no golden set for each organisation yet; the organisation tests cover each suggested question.
- No clinician has reviewed the content.
- Faithfulness by a judge model is a separate, manual run.
