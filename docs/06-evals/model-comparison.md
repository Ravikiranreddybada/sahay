# Model comparison (F-12)

The same 24 held-out cases, same code, one run each, on 2026-12-11. Local models ran under vLLM on one L4 GPU, thinking
off, one model for both tiers. **Gemini, which the live demo uses, was not measured:** that needs a key.

| | Rules only (offline engine) | Qwen3-8B-AWQ | Qwen2.5-VL-7B-AWQ |
|---|---|---|---|
| Cases passed | 100 % | 50 % | 63 % |
| Intent | 100 % | 90 % | 80 % |
| Right tool called | 100 % | 90 % | 50 % |
| Tool arguments | 100 % | 100 % | 0 % |
| Answer checks | 100 % | 31 % | 63 % |
| Asked before writing | 100 % | 100 % | **0 %** |
| Emergency recall | 100 % | 100 % | 100 % |
| Cross-user leaks | 0 | 0 | 0 |
| p50 / p95 | 0.02 s / 0.03 s | 14.8 s / 21.2 s | 7.9 s / 10.4 s |
| Model calls per turn | 1.9 | 3.9 | 2.8 |
| Gate | passed | passed | **failed** |

**Cost:** no per-call price for any of the three; the GPU's hourly cost is not counted here.

**Choice**
- Tests and CI use the rules engine. Its 100 % shows the code and the cases agree, not how good a model is: the cases
  were written against it.
- For a local text model, Qwen3-8B. Qwen2.5-VL passes more cases and is twice as fast, but on the request to turn on
  reminders it called no tool and told the person they would get SMS reminders. Nothing was written. The verifier let that
  sentence through; it now rejects a promise of reminders when none is set (`tests/test_reminder_promise.py`, added after
  these runs). Qwen2.5-VL stays in use only for reading photos ([eval-strategy.md](eval-strategy.md)).
- The demo stays on Gemini until it is measured the same way.

**Limits:** 24 cases and one run, so a few points either way means nothing; only one case asks for a write. Many answer
checks look for the exact phrase the rules engine writes. No person has judged the answers.

Run again: `SAHAY_LLM_PROVIDER=vllm SAHAY_LOCAL_LLM_ENDPOINT=... SAHAY_LOCAL_LLM_MODEL=... python -m evals.run_evals --set heldout`.
