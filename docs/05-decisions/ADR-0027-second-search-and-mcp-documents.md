# ADR-0027: One wider second search, two-query search, and MCP documents and prompts

Status: accepted, 2026-12-25. The two search features are off by default.

## Problem

Retrieval was one search with one text. If it found nothing useful, the assistant said "I am not sure" at once.
Outside AI apps could use our tools, but could not read our help documents.

## Decision

1. **Two-query search** (`SAHAY_MULTI_QUERY`): search with the person's own words and with the rewrite of the classifier,
   then join the lists by rank. There is no extra model call.
2. **Corrective search** (`SAHAY_CORRECTIVE_RAG`): if nothing was found, or the answer is "I do not know" from documents only,
   search once more: all variants, twice as many passages, no topic preference. It runs at most once for a turn. If it finds
   nothing new, the model is not asked again. It never runs for a record, a dose question or a suspected attack.
   The signal is the empty list or the abstention, because the retrieval score is a rank score and not a quality score.
3. **MCP resources**: the public help documents only. A person's records stay tools, with a scope and an audit row.
4. **MCP prompts**: three ready questions, shown only if the connection has the access that they need.

## Measured on 2026-12-25

| Check | Result |
|---|---|
| 81 labelled questions, hashed embedder, right passage in the first search | 47 |
| The same, after the wider second search | 54 |
| Golden set with the offline engine, each flag on and off | no change, all gates pass |

The second row is the most that the wider search can give. It is not a result for answers. **Not measured with a real
model:** both search flags, the specialists and the judge. The offline engine does not use the specialist prompts or the
judge, so its result says only that the flags break nothing. All four stay off until a run with a real model shows that
they help.

## Not chosen

- An extra model call that rewrites the question three times: more cost and time for each question.
- GraphRAG, agent-to-agent protocol and free-form long-term memory: no use case here yet.
