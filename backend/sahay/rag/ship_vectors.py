"""Make data/embeddings.sqlite, the document vectors that ship with the app.

The free tier allows about 100 texts a minute and the demo has about 200, so a server must not embed them
when it starts. Run this after a change in data/kb:

    GEMINI_API_KEY=... python -m sahay.rag.ship_vectors gemini-embedding-2
"""

from __future__ import annotations

import os
import sys
import time

from ..config import Settings, get_settings
from ..tenancy.knowledge import build_indexes
from .gemini_embed import GeminiEmbedder
from .index import HybridIndex

BATCH = 80
PAUSE_S = 65.0


def shipped_texts(s: Settings) -> list[str]:
    """Every text that the app embeds at start: the main knowledge base and each organisation's."""
    main = HybridIndex()
    main.load_dir(s.kb_dir)
    indexes = [main, *build_indexes(s.kb_dir).values()]
    return sorted({chunk.embed_text for index in indexes for chunk in index.chunks})


def main() -> None:
    s = get_settings()
    path = s.kb_dir.parent / "embeddings.sqlite"
    path.unlink(missing_ok=True)
    embedder = GeminiEmbedder(sys.argv[1], os.environ["GEMINI_API_KEY"], keep_in=path)
    texts = shipped_texts(s)
    for start in range(0, len(texts), BATCH):
        if start:
            time.sleep(PAUSE_S)
        if not embedder.embed(texts[start:start + BATCH]).any(axis=1).all():
            sys.exit("Some texts got no vector. Wait, then run this again.")
    print(f"{len(texts)} vectors written to {path}")


if __name__ == "__main__":
    main()
