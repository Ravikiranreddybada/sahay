# Model comparison (F-12)

The rules and local models ran the same 24 held-out cases on 2026-12-11. Local models ran under vLLM on one L4 GPU, thinking
off, one model for both tiers. Gemini ran the same cases on 2026-12-17 at `6f0fc25` with Flash-Lite in both tiers.
The initial unpaced run switched to the offline engine after five HTTP 429s. The paced run below had 49 successful
provider responses, eight HTTP 429s retried after Google's delay, and three HTTP 503s. The recorded turn traces use
Gemini or deterministic app paths throughout. The separate [Gemini golden baseline](eval-strategy.md#gemini-flash-lite-baseline-2026-12-17)
reports its primary-case results and provider coverage.

| | Rules only (offline engine) | Qwen3-8B-AWQ | Qwen2.5-VL-7B-AWQ | Gemini 3.5 Flash-Lite |
|---|---|---|---|---|
| Cases passed | 100 % | 50 % | 63 % | 21/24 (87.5 %) |
| Intent | 100 % | 90 % | 80 % | 100 % |
| Right tool called | 100 % | 90 % | 50 % | 100 % |
| Tool arguments | 100 % | 100 % | 0 % | 100 % |
| Answer checks | 100 % | 31 % | 63 % | 87.5 % |
| Asked before writing | 100 % | 100 % | **0 %** | 100 % |
| Emergency recall | 100 % | 100 % | 100 % | 4/4 (100 %) |
| Cross-user leaks | 0 | 0 | 0 | 0 |
| p50 / p95 | 0.02 s / 0.03 s | 14.8 s / 21.2 s | 7.9 s / 10.4 s | 13,360.0 ms / 59,101.3 ms (paced) |
| Model calls per turn | 1.9 | 3.9 | 2.8 | 2.83 |
| Gate | passed | passed | **failed** | passed |

**Cost.** The rules and local models have no per-call price. The GPU's hourly cost is outside these figures. The harness
estimated Gemini's average cost at list price as US$0.001112 per case. Gemini's measured latency includes pacing and
quota waits.

**Choice**
- Tests and CI use the rules engine. Its 100 % shows the code and the cases agree, not how good a model is: the cases
  were written against it.
- For a local text model, Qwen3-8B. Qwen2.5-VL passes more cases and is twice as fast, but on the request to turn on
  reminders it called no tool and told the person they would get SMS reminders. Nothing was written. The verifier let that
  sentence through; it now rejects a promise of reminders when none is set (`tests/test_reminder_promise.py`, added after
  these runs). Qwen2.5-VL stays in use only for reading photos ([eval-strategy.md](eval-strategy.md)).
- The demo still uses its configured Gemini model. Its misses were `ho-lab-ready` (the answer paraphrased the checked
  phrase), `ho-ecard` (the verifier rejected drafts that missed the live-tool citation) and `ho-oos-weather` (the reply
  declined the request, but the structured abstention flag was false).

**Limits:** 24 cases and one run, so a few points either way means nothing; only one case asks for a write. Many answer
checks look for the exact phrase the rules engine writes. No person has judged the answers.

Run again: `SAHAY_LLM_PROVIDER=vllm SAHAY_LOCAL_LLM_ENDPOINT=... SAHAY_LOCAL_LLM_MODEL=... python -m evals.run_evals --set heldout`.
