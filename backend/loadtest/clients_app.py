"""The API with made-up hospital systems, for ``loadtest/clients.py``. Never deploy this module.

Each host answers after 80 ms, as a normal record system does. ``dead.test`` never answers.
"""

import re
import time

import httpx

from sahay.connections.outbound import Outbound, set_outbound
from tests.fhir_server import FhirFake

ANSWER_S = 0.08
_hospital = FhirFake()


def _answer(request: httpx.Request) -> httpx.Response:
    host = request.headers["host"]
    if host == "dead.test":
        time.sleep(request.extensions["timeout"]["read"])
        raise httpx.ReadTimeout("no answer", request=request)
    time.sleep(ANSWER_S)
    request.headers["host"] = re.sub(r"^h\d+\.test$", "records.test", host)
    _hospital.asked.clear()
    return _hospital(request)


set_outbound(Outbound(lambda host, port: ("93.184.216.34",), httpx.MockTransport(_answer)))

from sahay.main import app  # noqa: E402, F401 - uvicorn reads it from here
