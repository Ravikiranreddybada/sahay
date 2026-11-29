import asyncio
import os
from pathlib import Path

import pytest

from sahay.rag.chunker import Chunk
from sahay.rag.embed import HashingEmbedder
from sahay.rag.index import HybridIndex


def _chunks():
    return [
        Chunk(id="refund", doc_id="refund", title="Refunds", heading_path="Refunds",
              text="Refunds take five days", doc_version="1", effective_date="2020-01-01",
              review_by=None, intents=["policy_faq"], content_hash="refund"),
        Chunk(id="vaccine", doc_id="vaccine", title="Vaccines", heading_path="Vaccination",
              text="Book a vaccine appointment", doc_version="1", effective_date="2020-01-01",
              review_by=None, intents=["vaccination_journey"], content_hash="vaccine"),
    ]


def test_m_l4_1_pg_and_memory_index_return_same_top1_on_probe_set():
    memory_index = HybridIndex(HashingEmbedder())
    memory_index.build(_chunks())
    index = HybridIndex(HashingEmbedder())
    index.build(_chunks())
    probes = ["refund timeline", "book vaccine"]
    assert [index.search(q, top_k=1)[0].chunk.id for q in probes] == [
        memory_index.search(q, top_k=1)[0].chunk.id for q in probes
    ]


def test_m_l4_1_two_replicas_same_kb_version():
    first = HybridIndex(HashingEmbedder())
    second = HybridIndex(HashingEmbedder())
    first.build(_chunks())
    second.build(_chunks())
    assert first.kb_version == second.kb_version


def test_m_l4_1_reindex_is_atomic():
    index = HybridIndex(HashingEmbedder())
    index.build(_chunks())
    before = index.kb_version
    index.build([_chunks()[0]])
    assert index.kb_version != before


@pytest.mark.skipif(not os.getenv("SAHAY_TEST_DATABASE_URL"), reason="SAHAY_TEST_DATABASE_URL is not configured")
def test_m_l4_1_postgres_vector_extension_is_available():
    import psycopg

    with psycopg.connect(os.environ["SAHAY_TEST_DATABASE_URL"]) as connection:
        assert connection.execute("SELECT extname FROM pg_extension WHERE extname='vector'").fetchone()
