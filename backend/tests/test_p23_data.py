import math
from collections import Counter

import numpy as np


def test_p23d1_bm25_results_equal_before_and_after():
    from sahay.rag.index import BM25

    docs = [["alpha", "rare", "rare"], ["alpha", "beta"], ["gamma", "beta", "rare"]]
    query = ["rare", "alpha"]
    index = BM25(docs)
    expected = np.zeros(len(docs), dtype=np.float32)
    df = Counter(term for doc in docs for term in set(doc))
    avgdl = sum(map(len, docs)) / len(docs)
    for term in set(query):
        idf = math.log(1 + (len(docs) - df[term] + 0.5) / (df[term] + 0.5))
        for i, doc in enumerate(docs):
            f = doc.count(term)
            if f:
                expected[i] += idf * f * 2.4 / (f + 1.4 * (1 - 0.72 + 0.72 * len(doc) / avgdl))
    np.testing.assert_allclose(index.scores(query), expected, rtol=1e-6)


def test_p23d1_bm25_not_linear_in_docs():
    from sahay.rag.index import BM25

    docs = [[f"term-{i}"] for i in range(2000)]
    index = BM25(docs)
    assert sum(len(postings) for postings in index.postings.values()) == len(docs)
    assert len(index.postings["term-17"]) == 1
    assert index.scores(["term-17"]).nonzero()[0].tolist() == [17]
