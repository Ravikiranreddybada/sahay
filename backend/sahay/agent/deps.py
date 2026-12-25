"""What each graph node gets: the services, the settings and the prompts."""

from __future__ import annotations

import asyncio
import functools
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ..config import Settings
from ..llm.distilled_classifier import DistilledClassifier
from ..llm.router import ModelRouter
from ..mcp_servers.hub import MCPHub
from ..obs.tracing import TraceStore
from ..rag.chunker import Chunk
from ..rag.index import Hit, HybridIndex
from ..reliability.cache import SemanticCache
from ..store.handoff import HandoffQueue
from ..store.sql import SqlBackend
from ..tenancy.catalog import DEFAULT_ORG, ORGS
from ..tenancy.live import is_live
from .state import AgentState

PROMPT_DIR = Path(__file__).parent / "prompts"
# Governing rule chunks that must be in context for an intent, whatever retrieval returns (INC-006).
PINNED_CHUNKS: dict[str, list[str]] = {"medical_advice": ["consultations#medical-advice-boundary"]}


def load_prompts() -> dict[str, str]:
    return {p.stem: p.read_text().strip() for p in PROMPT_DIR.glob("*.md")}


@dataclass
class Deps:
    settings: Settings
    router: ModelRouter
    hub: MCPHub
    index: HybridIndex
    cache: SemanticCache
    traces: TraceStore
    handoffs: HandoffQueue
    prompts: dict[str, str]
    sql: SqlBackend | None = None  # cross-store services: privacy, consent, channel ownership
    org_indexes: dict[str, HybridIndex] = field(default_factory=dict)
    documents: Any = None  # ClientDocuments: what each live client approved
    clients: Any = None  # ClientRouters on a live deployment: each client's own AI provider

    def index_for(self, org_id: str) -> HybridIndex:
        """An organisation without its own index is an error, never the default organisation's documents."""
        return self.index if org_id == DEFAULT_ORG else self.org_indexes[org_id]

    def kb_version_for(self, org_id: str) -> str:
        """A live client's documents are part of its setup version (``cache_tenant``)."""
        return "client" if is_live(org_id) else self.index_for(org_id).kb_version

    async def search(self, org_id: str, query: str, **kwargs: Any) -> list[Hit]:
        if is_live(org_id):
            return await self.documents.search(org_id, query, **kwargs)
        return await asyncio.to_thread(self.index_for(org_id).search, query, **kwargs)

    def rules_for(self, org_id: str, intent: str) -> list[Chunk]:
        """The governing rules of an intent. A live client gets Sahay's own rule, with none of our other text."""
        ids = PINNED_CHUNKS.get(intent, [])
        index = self.org_indexes[next(iter(ORGS))] if is_live(org_id) else self.index_for(org_id)
        by_id = {c.id: c for c in index.chunks} if ids else {}
        return [by_id[i] for i in ids if i in by_id]

    @functools.cached_property
    def classifier(self) -> DistilledClassifier | None:
        path = self.settings.distilled_classifier_path
        return DistilledClassifier.load(path) if path and path.exists() else None

    @property
    def kb_version(self) -> str:
        return self.index.kb_version


def cache_tenant(org: dict[str, Any] | None) -> str:
    """Whose answers may be reused. It changes when a live client changes its settings or a connection."""
    return DEFAULT_ORG if org is None else f"{org['id']}:{org['setup']}" if org.get("setup") else org["id"]


def coverage_gap(results: list[dict[str, Any]]) -> bool:
    """True when a medicine-database result says some interaction coverage is missing."""
    return any(isinstance(r.get("result"), dict) and r["result"].get("coverage_note") for r in results)


def history_text(state: AgentState, n: int = 4) -> str:
    return "\n".join(f"{m['role']}: {m['content']}" for m in state.get("messages", [])[-n:])
