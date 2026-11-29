from sahay.rag.artifacts import IndexArtifactStore, make_artifact
from sahay.rag.chunker import Chunk


def _chunks():
    return [Chunk(id="a", doc_id="doc", title="Title", heading_path="Heading", text="body",
                  doc_version="1", effective_date="2020-01-01", review_by=None,
                  intents=["policy_faq"], content_hash="abc")]


class MemoryObjectStore:
    def __init__(self):
        self.objects = {}
    def put_object(self, *, Bucket, Key, Body, **kwargs):
        self.objects[(Bucket, Key)] = Body
    def get_object(self, *, Bucket, Key):
        return {"Body": Bytes(self.objects[(Bucket, Key)])}


class Bytes:
    def __init__(self, value): self.value = value
    def read(self): return self.value


def test_m_l4_5_replicas_load_same_artifact_version() -> None:
    client = MemoryObjectStore()
    store = IndexArtifactStore(client, "kb")
    version = store.publish(_chunks(), embedder_id="hashing-v2-1024")
    first = store.load(version)
    second = store.load(version)
    assert first["kb_version"] == second["kb_version"] == version
    assert first == second


def test_m_l4_5_rolling_deploy_keeps_one_namespace() -> None:
    payload, version = make_artifact(_chunks(), embedder_id="model-v1")
    changed, changed_version = make_artifact(_chunks(), embedder_id="model-v2")
    assert version in payload.decode()
    assert changed_version in changed.decode()
    assert version != changed_version
