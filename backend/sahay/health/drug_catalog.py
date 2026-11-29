"""Provider-neutral contract for a licensed Indian drug-brand catalog.

No drug source is selected yet. This module carries the data contract only and
never infers ingredients or recommends treatment without a provider result.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class DrugIngredient:
    molecule: str
    strength: str | None = None
    dosage_form: str | None = None


@dataclass(frozen=True)
class DrugCatalogRecord:
    provider_id: str
    brand: str
    ingredients: tuple[DrugIngredient, ...]
    source_version: str
    license_id: str


class DrugCatalogProvider(Protocol):
    async def lookup_brand(self, brand: str) -> DrugCatalogRecord | None: ...


class DrugCatalogService:
    """Resolve an exact brand through an explicitly chosen catalog provider."""

    def __init__(self, provider: DrugCatalogProvider) -> None:
        self.provider = provider

    async def lookup(self, brand: str) -> DrugCatalogRecord | None:
        query = " ".join(brand.split())
        if not query:
            return None
        record = await self.provider.lookup_brand(query)
        if record and record.brand.casefold() != query.casefold():
            return None
        return record
