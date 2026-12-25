"""The medicine source of one client. When a source fails or does not know, the answer is "unknown", never "none".

openFDA says what a US product contains. It does not say whether two medicines interact.
DrugBank says both. A pair it does not list stays "unknown": a missing row is not a statement that a pair is safe.
"""

from __future__ import annotations

import base64
import logging
import re
import threading
import time
from collections import OrderedDict
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from typing import Any

from ..health.catalog import KNOWN_INTERACTION, UNKNOWN, Interaction, PairCoverage, Resolved
from .outbound import Outbound, OutboundError
from .store import Connection

log = logging.getLogger("sahay.connections")
OPENFDA = "https://api.fda.gov/drug/ndc.json"
DRUGBANK = "https://api.drugbank.com/v1"
KEEP_S = 3600.0
MAX_KEPT = 20_000
MAX_PAIR_IDS = 40  # DrugBank's limit for one question
_SEVERITY = {"major", "moderate", "minor"}
_STRENGTH = re.compile(r"\s*\d+(\.\d+)?\s*(mg|mcg|iu|g|ml|%)\b.*$", re.I)
_FORM = re.compile(r"\b(tablets?|tabs?|capsules?|caps?|syrup|oral)\b", re.I)
_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9 '\-]{1,79}")
# The salt of a molecule: "CLOPIDOGREL BISULFATE" and "clopidogrel" are one medicine for a duplicate check.
_SALTS = frozenset("""acetate anhydrous besylate bisulfate bromide calcium citrate dihydrate disodium fumarate hydrobromide hydrochloride
    hydrate magnesium maleate mesylate monohydrate phosphate potassium sodium succinate sulfate tartrate trihydrate""".split())
_IONS = frozenset({"calcium", "magnesium", "potassium", "sodium", "iron", "zinc", "ferrous", "aluminum", "lithium"})


@dataclass(frozen=True)
class Known:
    resolved: Resolved
    ids: tuple[tuple[str, str], ...] = ()  # (molecule, id at the source)


_kept: OrderedDict[tuple[tuple[str, int], str], tuple[float, Known]] = OrderedDict()
_lock = threading.Lock()


def base_name(name: str) -> str:
    words = " ".join(name.lower().split()).split(" ")
    while len(words) > 1 and words[-1] in _SALTS and not (len(words) == 2 and words[0] in _IONS):
        words = words[:-1]
    return " ".join(words)


def plain_name(name: str) -> str | None:
    """The brand or molecule without strength and form. None when it is not a plain name that can be sent."""
    text = " ".join(_FORM.sub(" ", _STRENGTH.sub("", name)).split())
    return text if _NAME.fullmatch(text) else None


def _none(name: str) -> Known:
    return Known(Resolved(name, None, [], None, False))


class NoMedicineSource:
    """A client without a medicine connection. Nothing is checked, and the answer says so."""

    name = "any medicine source, because none is connected"
    connected = False

    def resolve(self, name: str) -> Resolved:
        return _none(name).resolved

    def lookup(self, a: str, b: str) -> PairCoverage:
        return PairCoverage(UNKNOWN)

    def prepare(self, names: list[str]) -> None:
        return None


class _Source:
    """Shared part: names are kept for an hour for each connection; the rest lives for one tool call."""

    name = ""

    def __init__(self, conn: Connection, secret: str, out: Outbound, deadline: float) -> None:
        self.conn, self._secret, self._out, self._deadline = conn, secret, out, deadline
        self._seen: dict[str, Known] = {}

    def _ask(self, plain: str, name: str) -> Known:
        raise NotImplementedError

    def _known(self, name: str) -> Known:
        if name in self._seen:
            return self._seen[name]
        plain = plain_name(name)
        if plain is None:
            return _none(name)
        key = (self.conn.key, plain.lower())
        with _lock:
            held = _kept.get(key)
        if held and held[0] > time.monotonic():
            known = Known(Resolved(name, held[1].resolved.brand, list(held[1].resolved.molecules), held[1].resolved.strength,
                                   held[1].resolved.resolved), held[1].ids)
        else:
            try:
                known = self._ask(plain, name)
            except OutboundError as exc:
                log.warning("medicine source of %s failed: %s", self.conn.connection_id, exc.kind)
                known = _none(name)  # not kept: the next question tries again
            else:
                with _lock:
                    _kept[key] = (time.monotonic() + KEEP_S, known)
                    while len(_kept) > MAX_KEPT:
                        _kept.popitem(last=False)
        self._seen[name] = known
        return known

    def resolve(self, name: str) -> Resolved:
        return self._known(name).resolved

    def prepare(self, names: list[str]) -> None:
        new = [n for n in dict.fromkeys(names) if n not in self._seen]
        if len(new) > 1:
            with ThreadPoolExecutor(max_workers=6) as pool:
                list(pool.map(self._known, new))

    def lookup(self, a: str, b: str) -> PairCoverage:
        return PairCoverage(UNKNOWN)


def _one_answer(options: list[tuple[tuple[str, str], ...]]) -> tuple[tuple[str, str], ...]:
    """Products with one name can differ. Different contents mean that we do not know which one it is."""
    different = {tuple(sorted(o)) for o in options if o}
    return different.pop() if len(different) == 1 else ()


def _names(ingredient: dict[str, Any]) -> set[str]:
    """The name and the synonyms that DrugBank matched: it lists aspirin as acetylsalicylic acid."""
    hits = [re.sub(r"</?em>", "", str(h.get("value") or "")) for h in ingredient.get("hits") or []
            if isinstance(h, dict) and h.get("field") in {"synonyms", "name", "name.autocomplete"}]
    return {text.casefold() for text in (str(ingredient["name"]), *hits)}


def _resolved(name: str, brand: str | None, parts: tuple[tuple[str, str], ...]) -> Known:
    if not parts:
        return _none(name)
    return Known(Resolved(name, brand, [m for m, _ in parts], None, True), parts)


class OpenFda(_Source):
    name = "openFDA (US product list)"

    def _headers(self) -> dict[str, str]:  # in a header, so the key is in no address and in no log
        return {"Authorization": "Basic " + base64.b64encode(f"{self._secret}:".encode()).decode()} if self._secret else {}

    def _ask(self, plain: str, name: str) -> Known:
        try:
            body = self._out.request("GET", OPENFDA, key=self.conn.key, deadline=self._deadline, headers=self._headers(), params={
                "search": f'brand_name:"{plain}" generic_name:"{plain}"', "limit": "50"}).body
        except OutboundError as exc:
            if exc.kind == "missing":  # openFDA answers 404 for "no match"
                return _none(name)
            raise
        rows = [r for r in (body.get("results") if isinstance(body, dict) else None) or [] if isinstance(r, dict)]
        for field, brand in (("brand_name", True), ("generic_name", False)):
            exact = [r for r in rows if base_name(str(r.get(field) or "")) == base_name(plain)]
            options = [tuple((base_name(str(i["name"])), "") for i in r.get("active_ingredients") or [] if isinstance(i, dict) and i.get("name"))
                       for r in exact]
            if exact:
                return _resolved(name, name if brand else None, _one_answer(options))
        return _none(name)

    def check(self) -> bool:
        return self._ask("Plavix", "Plavix").resolved.molecules == ["clopidogrel"]


class DrugBank(_Source):
    name = "DrugBank"

    def __init__(self, conn: Connection, secret: str, out: Outbound, deadline: float) -> None:
        super().__init__(conn, secret, out, deadline)
        self._pairs: dict[tuple[str, str], Interaction] = {}
        self._asked: frozenset[str] = frozenset()

    def _get(self, path: str, params: dict[str, str]) -> Any:
        return self._out.request("GET", f"{DRUGBANK}/{path}", key=self.conn.key, deadline=self._deadline, params=params,
                                 headers={"Authorization": self._secret}).body

    def _ask(self, plain: str, name: str) -> Known:
        body = self._get("drug_names", {"q": plain, "region": self.conn.config["region"]})
        products = [p for p in (body.get("products") if isinstance(body, dict) else None) or [] if isinstance(p, dict)]
        exact = [p for p in products if str(p.get("name") or "").casefold() == plain.casefold()]
        options = [tuple((str(i["name"]).lower(), str(i["drugbank_id"])) for i in p.get("ingredients") or []
                         if isinstance(i, dict) and i.get("name") and i.get("drugbank_id")) for p in exact]
        if exact:
            return _resolved(name, name, _one_answer(options))
        found = self._get("ingredient_names", {"q": plain})
        same = {(str(i["name"]).lower(), str(i["drugbank_id"])) for i in (found if isinstance(found, list) else [])
                if isinstance(i, dict) and i.get("drugbank_id") and i.get("name") and base_name(plain) in _names(i)}
        return _resolved(name, None, tuple(same) if len(same) == 1 else ())

    def _ids(self) -> dict[str, str]:
        return {molecule: source_id for known in self._seen.values() for molecule, source_id in known.ids}

    def _read_pairs(self, ids: dict[str, str]) -> None:
        """One question for all medicines of this call."""
        names = {source_id: molecule for molecule, source_id in ids.items()}
        self._asked = frozenset(ids)
        body = self._get("ddi", {"drugbank_id": ",".join(sorted(names)[:MAX_PAIR_IDS])})
        for row in (body.get("interactions") if isinstance(body, dict) else None) or []:
            a, b = (names.get(str((row.get(k) or {}).get("drugbank_id"))) for k in ("ingredient", "affected_ingredient"))
            if a is None or b is None or a == b:
                continue
            x, y = sorted((a, b))
            severity = str(row.get("severity") or "").lower()
            text = " ".join(str(row.get("description") or "An interaction is recorded.").split())[:300].rstrip(".")
            self._pairs[(x, y)] = Interaction(x, y, severity if severity in _SEVERITY else "unrated", text, "DrugBank Clinical API")

    def lookup(self, a: str, b: str) -> PairCoverage:
        ids = self._ids()
        if a not in ids or b not in ids:
            return PairCoverage(UNKNOWN)
        if not {a, b} <= self._asked:
            try:
                self._read_pairs(ids)
            except OutboundError as exc:
                log.warning("interactions of %s failed: %s", self.conn.connection_id, exc.kind)
        found = self._pairs.get((a, b) if a < b else (b, a))
        return PairCoverage(KNOWN_INTERACTION, found) if found else PairCoverage(UNKNOWN)

    def check(self) -> bool:
        """Asks for both things that a real answer needs: a name, and a pair with a recorded interaction."""
        found = self._get("ingredient_names", {"q": "warfarin"})
        pair = self._get("ddi", {"drugbank_id": "DB00682,DB00945"})  # warfarin and aspirin
        return isinstance(found, list) and isinstance(pair, dict) and bool(pair.get("interactions"))


SOURCES: dict[str, Callable[[Connection, str, Outbound, float], OpenFda | DrugBank]] = {"openfda": OpenFda, "drugbank": DrugBank}
