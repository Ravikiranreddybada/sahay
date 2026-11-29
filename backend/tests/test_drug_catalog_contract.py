import pytest

from sahay.health.drug_catalog import DrugCatalogRecord, DrugCatalogService


@pytest.mark.asyncio
async def test_m13_provider_contract_requires_exact_brand_match() -> None:
    class Provider:
        async def lookup_brand(self, brand):
            return DrugCatalogRecord("id", "Brand A", (), "v1", "licensed-source-pending")

    service = DrugCatalogService(Provider())
    assert await service.lookup("Brand A") is not None
    assert await service.lookup("Brand") is None
