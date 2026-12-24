"""A small FHIR R4 server for tests. It checks the signed sign-in with the public key, as a hospital does."""

import json
import os
import threading
from urllib.parse import parse_qs

import httpx
import jwt
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec

BASE, TOKEN = "https://records.test/r4", "https://sign-in.test/token"
_SHARED = os.environ.get("SAHAY_TEST_FHIR_PEM", "")  # the load test has more than one process
_KEY = serialization.load_pem_private_key(_SHARED.encode(), None) if _SHARED else ec.generate_private_key(ec.SECP384R1())
PEM = _KEY.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()).decode()
CONFIG = {"base_url": BASE, "token_url": TOKEN, "client_id": "sahay", "key_id": "k1"}


def medicine(ref, name, status="active", patient="p1", **more):
    return {"resourceType": "MedicationRequest", "id": ref, "status": status, "intent": "order", "subject": {"reference": f"Patient/{patient}"},
            "medicationCodeableConcept": {"text": name}, "requester": {"display": "Dr Rao"}, "authoredOn": "2026-10-01",
            "dosageInstruction": [{"text": "One tablet at night"}], **more}


def lab(ref, code, value, unit, day, patient="p1", low=None, high=None, **more):
    limits = {k: {"value": v, "unit": unit} for k, v in (("low", low), ("high", high)) if v is not None}
    return {"resourceType": "Observation", "id": ref, "status": "final", "subject": {"reference": f"Patient/{patient}"},
            "code": {"text": f"Test {code}", "coding": [{"system": "http://loinc.org", "code": code}]}, "effectiveDateTime": day,
            "valueQuantity": {"value": value, "unit": unit}, "performer": [{"display": "Main Lab"}],
            **({"referenceRange": [limits]} if limits else {}), **more}


def visit(ref, start, patient="p1", status="booked"):
    return {"resourceType": "Appointment", "id": ref, "status": status, "start": start, "specialty": [{"text": "cardiology"}],
            "participant": [{"actor": {"reference": f"Patient/{patient}"}}, {"actor": {"reference": "Practitioner/d1", "display": "Dr Rao"}},
                            {"actor": {"reference": "Location/l1", "display": "Block B"}}]}


def patient(ref, name, number):
    return {"resourceType": "Patient", "id": ref, "name": [{"text": name}], "birthDate": "1960-02-03", "gender": "male",
            "identifier": [{"system": "urn:mrn", "value": number}]}


class FhirFake:
    def __init__(self):
        self.lock = threading.Lock()
        self.asked, self.tokens, self.down, self.leak = [], 0, False, []
        self.data = {
            "Patient": [patient("p1", "Suresh Iyer", "MRN-1"), patient("p2", "Suresh Iyer", "MRN-2")],
            "MedicationRequest": [medicine("m1", "Plavix 75 mg tablet"), medicine("m2", "Omeprazole 20 mg capsule"),
                                  medicine("m3", "Warfarin 5 mg", patient="p2")],
            "Observation": [lab("o1", "4548-4", 7.1, "%", "2026-01-10", high=5.7), lab("o2", "4548-4", 7.9, "%", "2026-06-10", high=5.7)],
            "Appointment": [visit("a1", "2099-01-05T04:30:00Z")],
        }

    def __call__(self, request):
        host, path = request.headers["host"], request.url.path
        with self.lock:
            self.asked.append(f"{request.method} {host}{path}")
        if self.down:
            return httpx.Response(503, text="private words of the hospital")
        if host == "sign-in.test":
            return self._sign_in(parse_qs(request.content.decode()))
        if request.headers.get("authorization") != "Bearer good-token":
            return httpx.Response(401)
        kind, _, ref = path.removeprefix("/r4/").partition("/")
        if kind == "metadata":
            return httpx.Response(200, json={"resourceType": "CapabilityStatement", "fhirVersion": "4.0.1"})
        if ref:
            found = next((r for r in self.data[kind] if r["id"] == ref), None)
            return httpx.Response(200, json=found) if found else httpx.Response(404)
        params = dict(request.url.params)
        rows = self.data[kind] + self.leak
        if kind == "Patient":
            rows = [r for r in rows if r["identifier"][0]["value"] == params["identifier"].rsplit("|")[-1]]
        else:
            rows = [r for r in rows if r in self.leak or f"Patient/{params['patient']}" in json.dumps(r)]
        return httpx.Response(200, json={"resourceType": "Bundle", "type": "searchset", "entry": [{"resource": r} for r in rows]})

    def _sign_in(self, form):
        claims = jwt.decode(form["client_assertion"][0], _KEY.public_key(), algorithms=["ES384"], audience=TOKEN)
        assert claims["iss"] == claims["sub"] == "sahay" and claims["exp"] - claims["iat"] <= 300
        assert jwt.get_unverified_header(form["client_assertion"][0])["kid"] == "k1"
        assert all(s.startswith("system/") and s.endswith(".rs") for s in form["scope"][0].split())  # read only
        self.tokens += 1
        return httpx.Response(200, json={"access_token": "good-token", "token_type": "bearer", "expires_in": 300})
