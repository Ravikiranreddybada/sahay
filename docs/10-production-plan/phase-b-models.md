# Phase B — Models: install, serve, wire, train

Rules: [agent-protocol.md](agent-protocol.md). Status: [tracker.md](tracker.md). All paths are under `backend/` unless noted.

Most client code already exists in `sahay/`. What is missing is libraries, running model servers, wiring and training.
Model names below are defaults to build with. Choosing the best one (bake-off) is [deferred](deferred.md).

## Machine
One NVIDIA L4 (23 GB), shared. On 2026-11-29 another process held about 12 GB, leaving about 11 GB. 32 CPU cores, 62 GB RAM.
Check `nvidia-smi` before loading anything.

| Model | Run on | Rough GPU memory (estimate, not measured) |
|---|---|---|
| LLM, 4-bit quant of Qwen3-8B | GPU | 7-9 GB with a small context |
| Embedder, reranker, normalizer, guardrail | CPU first; move to GPU if memory allows | 1-3 GB each |
| STT, TTS | Load only when needed | 2-4 GB each |
| Classifier training | GPU when the LLM is stopped, else CPU | depends on batch size |

They do not all fit on the GPU at once.

## B0 — Install (ML-0)
```bash
cd ~/sahay
uv venv .venv-serve --python 3.12
uv pip install --python .venv-serve/bin/python vllm fastapi uvicorn
uv venv .venv-ml --python 3.12
uv pip install --python .venv-ml/bin/python torch transformers datasets accelerate peft scikit-learn sentencepiece
uv pip freeze --python .venv-serve/bin/python > backend/requirements-serve.lock
uv pip freeze --python .venv-ml/bin/python    > backend/requirements-ml.lock
```
Add `.venv-serve/`, `.venv-ml/` and `models/` to `.gitignore`. Keep these libraries out of the API image.
The small servers in B1 need their own extra packages; add them to `.venv-serve` and refreeze.
Some model repos are gated on Hugging Face: you must accept their terms with your own account. If a download is refused, use an open model or mark the item `SKIPPED`.

## B1 — Serve models
New code: `backend/model_servers/` (one small FastAPI app per custom contract), plus a `models` profile in `docker-compose.yml`.
Suggested ports 8201-8207; check they are free. Set the settings in your local environment, not in committed `.env` files.

| ID | Build | Contract the app already expects | Settings |
|---|---|---|---|
| M-L4-2 | vLLM with the quantised LLM, limited with `--gpu-memory-utilization` to fit the free memory. | OpenAI `/v1/chat/completions`; served model name must equal `SAHAY_LOCAL_LLM_MODEL` | `SAHAY_LOCAL_LLM_ENABLED=true`, `SAHAY_LOCAL_LLM_ENDPOINT`, `SAHAY_LOCAL_LLM_MODEL`; price row in `llm/models.yaml` |
| M-1 | Text Embeddings Inference with `BAAI/bge-m3` (1024 dims, matches the fallback embedder and migration 016). | `POST /embed {"inputs":[…]}` -> matrix | `SAHAY_TEI_ENDPOINT`, `SAHAY_TEI_MODEL` |
| M-2 | TEI with `BAAI/bge-reranker-v2-m3`. | `POST /rerank {"query","texts"}` | `SAHAY_RERANKER_ENDPOINT` |
| S-13 | Guardrail server around an open prompt-injection or safety classifier. | `POST /classify {"text"}` -> `{"flagged": bool}`, within 0.3 s | `SAHAY_GUARDRAIL_ENABLED`, `SAHAY_GUARDRAIL_ENDPOINT` |
| M-16 | Normalizer server around IndicTrans2 (Hindi/Hinglish to English for retrieval only). | `POST /normalize {"text"}` -> `{"text"}`, within 1 s | `SAHAY_QUERY_NORMALIZER_ENABLED`, `SAHAY_QUERY_NORMALIZER_ENDPOINT` |

The guardrail fails closed by default: if it is enabled and its server is down, non-emergency turns are refused.
TEI failures fall back to the hashing embedder without an error, so check the server log to see that it is really used.

## B2 — Wire what nothing calls yet
| ID | Build | Files |
|---|---|---|
| M-L4-1 | (Off by default since 2026-12-05, `SAHAY_SHARED_INDEX_ENABLED`: it breaks chat when on.) Select `PostgresHybridIndex` when a database URL is set; load the KB into it at startup or by a command. The compose Postgres image already has pgvector. | `factory.py`, `rag/pg_index.py` |
| M-L4-5 | Publish one versioned index artifact (database rows first, S3 optional) that all replicas load. | `rag/artifacts.py`, `rag/index.py` |
| M-14 | Whisper server exposing `POST /transcriptions` (multipart `file`, `language`) -> `{"text","language"}`; add endpoint settings, an API upload route, and point web voice input at it. | new server, `llm/stt_adapter.py`, `api/`, `web/` |
| M-15 | TTS server exposing `POST /synthesize {"text","language","format"}` -> audio bytes; settings, API route, play button in web. | new server, `llm/tts_adapter.py`, `api/`, `web/` |

## B3 — Train the intent classifier
The current classifier is a dependency-free Naive Bayes. Replace it with a small multilingual encoder.

| ID | Build | Files |
|---|---|---|
| ML-1 | Dataset builder: synthetic English, Hinglish and Devanagari examples for the 12 intents in `agent/schemas.py`, with a `synthetic: true` field and a train/dev split. Do not use `golden*.yaml`, `heldout.yaml` or `counterfactual.yaml` as training data; keep them clean for later evaluation. Change the default input of `evals/distill/train.py`, which points at `golden.yaml` today. | new `evals/distill/build_dataset.py` |
| M-12 | Run the existing Hinglish augmentation over the training split. Needs a lexicon: write a small own-made TSV, or use a corpus whose licence you have read. | `evals/distill/augment_hinglish.py` |
| M-L4-4 | Fine-tune an encoder (default `google/muril-base-cased`), save to `models/intent/`, add an `EncoderClassifier` with the same `predict(text) -> (intent, confidence)`, and load it from `SAHAY_DISTILLED_CLASSIFIER_PATH`. Low confidence still falls back to the LLM; emergency triage is untouched. The API needs the inference library, so either serve it as another model server or add a CPU runtime to the app dependencies. | `evals/distill/train.py`, new classifier, `agent/graph.py` |

Record what was trained (model, data counts, command, time) in `models/intent/README.md`. Accuracy is "not measured" until you evaluate it.

## Order
ML-0 -> M-L4-2, M-1, M-2 -> M-L4-1, M-L4-5 -> ML-1, M-12, M-L4-4 -> S-13, M-16, M-14, M-15.

## Built implementation notes (2026-11-29)

The isolated serving and training environments are locked in `requirements-serve.lock`
and `requirements-ml.lock`; neither is part of the API image. `docker compose --profile
models up` exposes the local contracts on ports 8201–8207. It is opt-in because the L4
is shared. The intent dataset and its Hinglish augmentation are synthetic; training used
28 train examples from that dataset and accuracy is not measured.

## Run check on this machine (2026-12-05)
Each server was started from `.venv-serve` on localhost and sent one request (the LLM from the local
`vllm/vllm-openai:v0.26.0` image), then stopped. This is a smoke check, not an accuracy measurement,
and the app was not run against these servers.

| Server | Result |
|---|---|
| LLM (`Qwen/Qwen3-8B-AWQ`) | Answers from the container (`--max-model-len 4096`, GPU share 0.45). `vllm serve` from `.venv-serve` fails compiling a Triton helper against `libcuda` |
| Embedder, reranker | Work on GPU |
| STT | Works on CPU (silent audio only). Needed `av<16` (lock updated). On GPU it fails: `libcublas.so.12` missing |
| Guardrail | Keyword pattern, not a trained classifier; misses a Hinglish instruction override |
| Normalizer | Does not translate: returns the input unchanged and hides the error |
| TTS | Not run: it uses gTTS, which sends the text to Google |

Compose `models` profile (read, not run): the small servers build from the API image, which has no model
libraries; no service requests a GPU; host port 8201 is already in use on this machine.
