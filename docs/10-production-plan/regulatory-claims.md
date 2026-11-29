# Regulatory claim inventory (P23-S7)

Prepared 2026-11-28 from the requested text search. This is an inventory only;
it does not determine whether Sahay is medical-device software or make a regulatory
claim. Human decision H-6 and appropriate regulatory review remain required.

| Location | Line | Matched wording | Context |
|---|---:|---|---|
| `README.md` | 21 | "it's safe" | The grounding scorecard rejects safety verdicts; it is a guardrail description, not a product claim. |
| `backend/sahay/agent/prompts/classify.md` | 4 | prescription | Classifies an order's prescription hold. |
| `backend/sahay/agent/prompts/classify.md` | 13 | diagnose | Routes medical-advice requests. |
| `backend/sahay/agent/prompts/system.md` | 7 | diagnose, medicine | Explicitly says the assistant is not a doctor and must not diagnose, recommend medicine, or change a dose. |
| `backend/sahay/agent/prompts/system.md` | 11 | safe | Explicitly forbids calling a combination safe or directing a patient to start, stop, or change medicine. |

The search also found safety-policy and architecture references under `docs/`; those
are engineering documentation rather than user-visible product text and are excluded
from this inventory.
