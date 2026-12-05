# Sahay engineering walkthrough

## Sequence

1. The deterministic guard checks emergencies before any model call.
2. The agent classifies, uses consent-scoped tools, retrieves grounded evidence, and verifies citations.
3. A proposed write pauses for confirmation; a durable outbox dispatches channel work with retry and idempotency keys.
4. Document PDFs are encrypted, extracted into a user-visible draft, and only become saved documents after an explicit confirmation.

## Trade-offs

SQLite makes the local demonstration self-contained; PostgreSQL adapters provide the production concurrency boundary. Hybrid BM25 plus embeddings improves exact identifiers and paraphrases but needs maintained documents. The system records token-based estimated cost from configured prices; billing accuracy is not measured. With live sending on, proactive WhatsApp reminders are held (not marked sent) until an approved template id is configured.

## Run guide

Create the backend environment, install `backend/requirements.lock`, then run `uvicorn sahay.main:app --reload` from `backend/`. For the web app, run `npm install` and `npm run dev` from `web/`. Java reminder MCP builds with Java 21 and Maven from `mcp-java/`.
