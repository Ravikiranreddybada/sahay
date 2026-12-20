# Sahay engineering walkthrough

## Sequence

See the [chat and confirmation sequence](../03-architecture/architecture-overview.md#chat-and-confirmation) and the [live demo topology](../../README.md).

## Trade-offs

SQLite makes the local demonstration self-contained; PostgreSQL adapters provide the production concurrency boundary. Hybrid BM25 plus embeddings improves exact identifiers and paraphrases but needs maintained documents. The system records token-based estimated cost from configured prices; billing accuracy is not measured. With live sending on, proactive WhatsApp reminders are held (not marked sent) until an approved template id is configured.

## Run guide

Follow the [README quickstart](../../README.md#run-locally). The separate Java reminder MCP builds with Java 21 and Maven from `mcp-java/`.
