"""Each client's own medicine source. When it does not know, the answer is "unknown"."""

import base64
import time

import httpx
import pytest

from sahay.connections import medicines
from sahay.connections.outbound import Outbound
from sahay.connections.store import Connection
from sahay.health.catalog import KNOWN_INTERACTION, UNKNOWN

DRUGS = {"warfarin": "DB00682", "acetylsalicylic acid": "DB00945", "atorvastatin": "DB01076"}
SYNONYMS = {"aspirin": "acetylsalicylic acid"}


def source(kind, handler, secret="made-up-key"):
    medicines._kept.clear()
    conn = Connection("CN-1", "c-1", "medicines", kind, {"region": "us"}, "", "", True, 1, "passed", "", None, 0.0)
    return medicines.SOURCES[kind](conn, secret, Outbound(lambda h, p: ("93.184.216.34",), httpx.MockTransport(handler)), time.monotonic() + 5)


class DrugBankFake:
    def __init__(self):
        self.asked = []

    def __call__(self, request):
        q, path = dict(request.url.params), request.url.path
        self.asked.append(path)
        if request.headers["authorization"] != "made-up-key":
            return httpx.Response(401)
        if path.endswith("drug_names"):
            items = [("Lipitor", "atorvastatin")] if q["q"].lower() == "lipitor" else []
            return httpx.Response(200, json={"products": [{"name": n, "ingredients": [{"drugbank_id": DRUGS[m], "name": m.title()}]} for n, m in items]})
        if path.endswith("ingredient_names"):
            name = SYNONYMS.get(q["q"].lower(), q["q"].lower())
            hits = [{"field": "synonyms", "value": f"<em>{q['q']}</em>"}]
            return httpx.Response(200, json=[{"drugbank_id": DRUGS[name], "name": name.title(), "hits": hits}] if name in DRUGS else [])
        ids = set(q["drugbank_id"].split(","))
        rows = [{"ingredient": {"drugbank_id": "DB00945"}, "affected_ingredient": {"drugbank_id": "DB00682"}, "severity": "major",
                 "description": "The risk of bleeding can be increased."}] if {"DB00945", "DB00682"} <= ids else []
        return httpx.Response(200, json={"interactions": rows, "total_results": len(rows)})


def test_drugbank_gives_contents_and_recorded_pairs_with_one_question():
    fake = DrugBankFake()
    s = source("drugbank", fake)
    assert s.check()
    fake.asked.clear()
    s.prepare(["Warfarin 5 mg", "Aspirin 75 mg tablet", "Lipitor 10 mg"])
    molecules = [s.resolve(n).molecules[0] for n in ("Warfarin 5 mg", "Aspirin 75 mg tablet", "Lipitor 10 mg")]
    assert molecules == ["warfarin", "acetylsalicylic acid", "atorvastatin"]
    found = s.lookup("acetylsalicylic acid", "warfarin")
    assert (found.status, found.interaction.severity, found.interaction.source) == (KNOWN_INTERACTION, "major", "DrugBank Clinical API")
    assert s.lookup("atorvastatin", "warfarin").status == UNKNOWN  # a missing row is not "no interaction"
    assert fake.asked.count("/v1/ddi") == 1


def fda(rows):
    return lambda request: httpx.Response(200, json={"results": rows}) if rows else httpx.Response(404, json={"error": {"code": "NOT_FOUND"}})


def product(brand, generic, *contents):
    return {"brand_name": brand, "generic_name": generic, "active_ingredients": [{"name": c, "strength": "1"} for c in contents]}


def test_openfda_says_what_a_medicine_contains_and_never_that_a_pair_was_checked():
    s = source("openfda", fda([product("Plavix", "clopidogrel", "CLOPIDOGREL BISULFATE")]))
    assert s.resolve("Plavix 75 mg tablet").molecules == ["clopidogrel"]
    assert s.lookup("aspirin", "clopidogrel").status == UNKNOWN
    assert source("openfda", fda([])).resolve("Ecosprin").resolved is False


def test_products_with_one_name_and_different_contents_stay_unknown():
    s = source("openfda", fda([product("Relief", "a", "ASPIRIN"), product("Relief", "b", "IBUPROFEN")]))
    assert s.resolve("Relief").resolved is False


@pytest.mark.parametrize("kind", ["openfda", "drugbank"])
def test_a_failing_source_gives_unknown_and_is_asked_again_later(kind):
    s = source(kind, lambda r: httpx.Response(500))
    assert s.resolve("Plavix").resolved is False and s.lookup("a", "b").status == UNKNOWN
    assert medicines._kept == {}


def test_the_key_is_in_a_header_and_not_in_the_address():
    seen = []
    source("openfda", lambda r: seen.append(r) or httpx.Response(404)).resolve("Plavix")
    assert "made-up-key" not in str(seen[0].url)
    assert base64.b64decode(seen[0].headers["authorization"].split()[1]) == b"made-up-key:"


def test_a_name_cannot_change_the_question():
    asked = []
    s = source("openfda", lambda r: asked.append(r) or httpx.Response(404))
    assert s.resolve('x" OR brand_name:"y').resolved is False and asked == []


@pytest.mark.parametrize(("name", "base"), [("CLOPIDOGREL BISULFATE", "clopidogrel"), ("losartan potassium", "losartan"),
                                            ("calcium citrate", "calcium citrate"), ("sodium", "sodium")])
def test_a_salt_is_the_same_medicine(name, base):
    assert medicines.base_name(name) == base
