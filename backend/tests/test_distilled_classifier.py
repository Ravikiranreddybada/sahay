import json
from pathlib import Path

import pytest

from sahay.llm.distilled_classifier import DistilledClassifier, classify_or_fallback


@pytest.mark.asyncio
async def test_m_l4_4_low_confidence_falls_back_to_llm() -> None:
    model = DistilledClassifier.train([("order status", "order_status"), ("refund", "refund_cancel")])
    calls = []
    async def llm(text):
        calls.append(text)
        return "policy_faq"
    result = await classify_or_fallback(model, "unseen language phrase", llm, threshold=0.99)
    assert result == "policy_faq"
    assert calls == ["unseen language phrase"]


@pytest.mark.asyncio
async def test_m_l4_4_emergency_not_routed_through_classifier() -> None:
    class Spy:
        def predict(self, text):
            raise AssertionError("emergency classifier must bypass the distilled model")
    result = await classify_or_fallback(Spy(), "chest pain", lambda text: _llm("wrong"), emergency=True)
    assert result == "emergency"


async def _llm(value):
    return value


def test_m_l4_4_inference_matches_saved_fixture_predictions(tmp_path) -> None:
    fixture = tmp_path / "fixture.json"
    model = DistilledClassifier.train([("track my order", "order_status"), ("book a lab", "lab_booking")])
    fixture.write_text(json.dumps({"model": model.to_dict(), "probes": [
        {"text": "track my order", "intent": "order_status"}, {"text": "book a lab", "intent": "lab_booking"}
    ]}))
    saved = json.loads(fixture.read_text())
    loaded = DistilledClassifier.from_dict(saved["model"])
    assert [loaded.predict(row["text"])[0] for row in saved["probes"]] == [row["intent"] for row in saved["probes"]]
