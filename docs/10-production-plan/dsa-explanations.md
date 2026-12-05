# Whiteboard explanations

## Reciprocal Rank Fusion (RRF)

RRF combines ranked lists without comparing incompatible score scales: a document receives `1 / (k + rank)` from each list, then the contributions are summed. Here it blends BM25 exact matches and dense semantic matches.

## BM25 inverted index

An inverted index maps each term to document ids and term frequencies. BM25 uses those postings, inverse document frequency, and a length normalization term so a short exact match is not drowned out by a long document.

## Luhn and Verhoeff

Both are check-digit algorithms. Luhn doubles alternate digits from the right and folds products above nine; Verhoeff applies permutations and a multiplication table, catching more transpositions. They reject mistyped identifiers before an external lookup; neither authenticates a person.

## The bounded loop

Agent tool planning has a fixed maximum number of steps. Each step is scoped to the session user, duplicate calls are blocked, and write tools interrupt for confirmation. A bound turns a potentially unbounded model loop into predictable latency and cost.
