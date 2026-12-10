import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

from sahay.rag.chunker import chunk_document
from sahay.rag.index import HybridIndex


def _chunks(text: str):
    return chunk_document("doc", f"---\ntitle: Test\nversion: '1'\n---\n# Test\n## Rule\n{text}")


class SlowEmbedder:
    id = "slow"
    dim = 2

    def __init__(self) -> None:
        self.active = 0
        self.max_active = 0
        self.lock = threading.Lock()

    def embed(self, texts: list[str]) -> np.ndarray:
        with self.lock:
            self.active += 1
            self.max_active = max(self.max_active, self.active)
        time.sleep(0.02)
        with self.lock:
            self.active -= 1
        return np.array([[1.0, 0.0] for _ in texts], dtype=np.float32)


def test_d8_concurrent_reloads_do_not_corrupt_vectors() -> None:
    embedder = SlowEmbedder()
    index = HybridIndex(embedder)
    with ThreadPoolExecutor(max_workers=2) as pool:
        list(pool.map(index.build, [_chunks("alpha"), _chunks("beta")]))
    assert embedder.max_active == 1
    assert len(index.chunks) == len(index.vectors) == 1


def test_d8_kb_version_same_across_instances(tmp_path: Path) -> None:
    (tmp_path / "a.md").write_text("---\ndoc_id: a\nversion: '1'\n---\n# A\n## R\nsame content")
    first, second = HybridIndex(), HybridIndex()
    first.load_dir(tmp_path)
    second.load_dir(tmp_path)
    assert first.kb_version == second.kb_version


def test_d8_reads_never_see_partial_index() -> None:
    index = HybridIndex(SlowEmbedder())
    index.build(_chunks("alpha"))
    with ThreadPoolExecutor(max_workers=2) as pool:
        building = pool.submit(index.build, _chunks("beta"))
        observed = pool.submit(lambda: (len(index.chunks), len(index.vectors))).result()
        building.result()
    assert observed in {(1, 1)}
