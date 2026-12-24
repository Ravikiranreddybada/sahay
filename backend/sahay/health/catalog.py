"""Medicine catalog and interaction table. The database decides; the model only explains.

Indian prescriptions name brands, not molecules. One molecule reaches a patient through
several products from several prescribers ("Atorva 10" from the cardiologist, "Ecosprin-AV"
from the GP), and fixed-dose combinations hide molecules inside them (Combiflam is
ibuprofen + paracetamol). So every medicine is resolved to molecules first, and the
duplicate / interaction checks run on molecules, deterministically, against this table.

Ideas from shivama205/parchi (brand -> molecule incl. FDCs, duplicate therapy) and
rxcheck ("the database decides whether an interaction exists; the LLM only explains").

The interaction rows are a small curated demo set of well-documented pairs, each with its
source. It is NOT a clinical reference. An empty result means "none recorded here", never
"safe": coverage is reported as `unknown`, and the tool output and the verifier both enforce
that wording. A licensed source plugs in through `InteractionSource` and
`DrugCatalogProvider`.
"""

from __future__ import annotations

import asyncio
import importlib
import logging
import re
from contextvars import ContextVar
from dataclasses import dataclass
from functools import lru_cache
from typing import Any, Protocol

from ..config import get_settings
from .drug_catalog import DrugCatalogRecord, DrugCatalogService, DrugIngredient

log = logging.getLogger("sahay.catalog")

# brand (lower-case key) -> (display name, molecules, strength)
BRANDS: dict[str, tuple[str, list[str], str]] = {
    "ecosprin 75": ("Ecosprin 75", ["aspirin"], "75 mg"),
    "ecosprin-av 75": ("Ecosprin-AV 75", ["aspirin", "atorvastatin"], "75 mg / 10 mg"),
    "atorva 10": ("Atorva 10", ["atorvastatin"], "10 mg"),
    "clopilet 75": ("Clopilet 75", ["clopidogrel"], "75 mg"),
    "omez 20": ("Omez 20", ["omeprazole"], "20 mg"),
    "pan 40": ("Pan 40", ["pantoprazole"], "40 mg"),
    "pan-d": ("Pan-D", ["pantoprazole", "domperidone"], "40 mg / 30 mg"),
    "glycomet 500": ("Glycomet 500", ["metformin"], "500 mg"),
    "telma 40": ("Telma 40", ["telmisartan"], "40 mg"),
    "thyronorm 50": ("Thyronorm 50", ["levothyroxine"], "50 mcg"),
    "dolo 650": ("Dolo 650", ["paracetamol"], "650 mg"),
    "crocin 650": ("Crocin 650", ["paracetamol"], "650 mg"),
    "combiflam": ("Combiflam", ["ibuprofen", "paracetamol"], "400 mg / 325 mg"),
    "brufen 400": ("Brufen 400", ["ibuprofen"], "400 mg"),
    "claribid 500": ("Claribid 500", ["clarithromycin"], "500 mg"),
    "cetzine 10": ("Cetzine 10", ["cetirizine"], "10 mg"),
    "shelcal 500": ("Shelcal 500", ["calcium carbonate", "cholecalciferol"], "500 mg / 250 IU"),
}
# Short names people actually type ("Brufen", "Dolo", "Ecosprin AV").
ALIASES: dict[str, str] = {
    "ecosprin": "ecosprin 75", "ecosprin av": "ecosprin-av 75", "ecosprin-av": "ecosprin-av 75", "atorva": "atorva 10",
    # no bare "pan": it is also the PAN card every Indian user mentions
    "clopilet": "clopilet 75", "omez": "omez 20", "pan d": "pan-d", "glycomet": "glycomet 500",
    "telma": "telma 40", "thyronorm": "thyronorm 50", "dolo": "dolo 650", "crocin": "crocin 650", "brufen": "brufen 400",
    "claribid": "claribid 500", "cetzine": "cetzine 10", "shelcal": "shelcal 500",
}
MOLECULES = sorted({m for _, ms, _ in BRANDS.values() for m in ms} | {"warfarin"})
MOLECULE_ALIASES = {"acetaminophen": "paracetamol", "asa": "aspirin"}


@dataclass(frozen=True)
class Interaction:
    a: str
    b: str
    severity: str  # major | moderate
    effect: str
    source: str


_PAIRS = [
    Interaction("clopidogrel", "omeprazole", "major",
                "omeprazole can reduce how well clopidogrel prevents clots (CYP2C19 inhibition)",
                "US FDA clopidogrel label, boxed warning section"),
    Interaction("aspirin", "clopidogrel", "moderate",
                "taking both raises bleeding risk; doctors often prescribe this pair on purpose after a heart event",
                "ACC/AHA dual antiplatelet therapy guideline"),
    Interaction("aspirin", "ibuprofen", "moderate",
                "ibuprofen can block low-dose aspirin's heart-protective effect and adds stomach-bleeding risk",
                "US FDA 2006 science paper on ibuprofen and low-dose aspirin"),
    Interaction("clopidogrel", "ibuprofen", "moderate",
                "a painkiller of the NSAID type with an antiplatelet medicine raises bleeding risk",
                "US FDA clopidogrel label, drug interactions section"),
    Interaction("atorvastatin", "clarithromycin", "major",
                "clarithromycin raises atorvastatin levels and the risk of muscle damage (CYP3A4)",
                "US FDA atorvastatin label, drug interactions section"),
    Interaction("ibuprofen", "warfarin", "major",
                "raises bleeding risk", "US FDA warfarin label"),
    Interaction("aspirin", "warfarin", "major",
                "raises bleeding risk", "US FDA warfarin label"),
]
INTERACTIONS: dict[tuple[str, str], Interaction] = {tuple(sorted((i.a, i.b))): i for i in _PAIRS}  # type: ignore[misc]


@dataclass
class Resolved:
    query: str
    brand: str | None
    molecules: list[str]
    strength: str | None
    resolved: bool


def resolve(name: str) -> Resolved:
    """Brand or molecule name -> molecules. Unknown names stay unresolved (never guessed)."""
    key = re.sub(r"\s+", " ", name.strip().lower())
    key = re.sub(r"\b(tablets?|tabs?|capsules?|syrup)\b", "", key).strip()
    key = re.sub(r"\s*x\s*\d+$", "", key).strip()  # order lines: "Paracetamol 650mg x15"
    key = ALIASES.get(key, key)
    if key in BRANDS:
        disp, mols, strength = BRANDS[key]
        return Resolved(name, disp, list(mols), strength, True)
    bare = re.sub(r"\s*\d+(\.\d+)?\s*(mg|mcg|iu|g|ml)\b.*$", "", key).strip()
    bare = MOLECULE_ALIASES.get(bare, bare)
    if bare in MOLECULES:
        return Resolved(name, None, [bare], None, True)
    if bare in ALIASES:
        return resolve(ALIASES[bare])
    return Resolved(name, None, [], None, False)


def find_mentions(text: str) -> list[str]:
    """Catalog brands / molecules mentioned in free text, longest match first."""
    low = text.lower()
    names = sorted(set(BRANDS) | set(ALIASES) | set(MOLECULES) | set(MOLECULE_ALIASES), key=len, reverse=True)
    found: list[tuple[int, str]] = []
    taken: list[tuple[int, int]] = []
    for n in names:
        for m in re.finditer(rf"(?<![a-z]){re.escape(n)}(?![a-z])", low):
            if any(s <= m.start() < e for s, e in taken):
                continue
            taken.append((m.start(), m.end()))
            found.append((m.start(), text[m.start():m.end()]))
    return [t for _, t in sorted(found)]


# ------------------------------------------------------------------ interaction coverage
# Three states, never two: a pair is recorded as interacting, reviewed and recorded as not
# interacting, or simply not covered. "Not covered" is `unknown` and is never shown as safe.
KNOWN_INTERACTION = "known_interaction"
KNOWN_NONE = "known_none"
UNKNOWN = "unknown"
UNKNOWN_ADVICE = "Interaction coverage is unknown for some of these medicines. Please ask your pharmacist or doctor."


@dataclass(frozen=True)
class PairCoverage:
    status: str  # KNOWN_INTERACTION | KNOWN_NONE | UNKNOWN
    interaction: Interaction | None = None


class InteractionSource(Protocol):
    """Where interaction facts come from. `a` and `b` are molecule names in sorted order."""

    source_id: str

    def lookup(self, a: str, b: str) -> PairCoverage: ...


class CuratedInteractionSource:
    """The demo table above. It lists interactions only - nobody reviewed any pair as free of
    one - so every pair outside the table is `unknown`."""

    source_id = "sahay-curated-demo"

    def lookup(self, a: str, b: str) -> PairCoverage:
        found = INTERACTIONS.get((a, b))
        return PairCoverage(KNOWN_INTERACTION, found) if found else PairCoverage(UNKNOWN)


def _load(spec: str) -> Any:
    module, _, name = spec.partition(":")
    return getattr(importlib.import_module(module), name)()


@lru_cache(maxsize=1)
def interaction_source() -> InteractionSource:
    spec = get_settings().interaction_source
    return _load(spec) if spec else CuratedInteractionSource()


class ClientMedicines(Protocol):
    """The medicine source of one live client (``connections/medicines.py``)."""

    name: str

    def resolve(self, name: str) -> Resolved: ...

    def lookup(self, a: str, b: str) -> PairCoverage: ...

    def prepare(self, names: list[str]) -> None: ...


# Set for each tool call of a live client. The demo table is never used for such a call.
_client: ContextVar[ClientMedicines | None] = ContextVar("sahay_medicines", default=None)


def use_client_source(source: ClientMedicines | None) -> None:
    _client.set(source)


def source_name() -> str:
    source = _client.get()
    return source.name if source else "Sahay's medicine database"


def has_source() -> bool:
    """False only for a live client that has not connected a medicine source."""
    source = _client.get()
    return source is None or getattr(source, "connected", True)


def prepare(names: list[str]) -> None:
    """Lets a client's source ask for several medicines at the same time."""
    if source := _client.get():
        source.prepare(names)


def pair_coverage(a: str, b: str) -> PairCoverage:
    x, y = sorted((a, b))
    try:
        return (_client.get() or interaction_source()).lookup(x, y)
    except Exception as exc:  # noqa: BLE001 - a failing source means we do not know
        log.error("interaction source failed: %s", type(exc).__name__)
        return PairCoverage(UNKNOWN)


def assess_pairs(pairs: list[tuple[str, str]], *, unresolved: bool = False) -> tuple[str, list[Interaction]]:
    """Coverage for a set of molecule pairs. `known_none` needs at least one pair, every
    pair reviewed, and every medicine identified."""
    results = [pair_coverage(a, b) for a, b in pairs]
    found = [r.interaction for r in results if r.interaction is not None]
    if found:
        return KNOWN_INTERACTION, found
    if results and not unresolved and all(r.status == KNOWN_NONE for r in results):
        return KNOWN_NONE, []
    return UNKNOWN, []


def molecule_pairs(molecules: list[str]) -> list[tuple[str, str]]:
    ms = sorted(set(molecules))
    return [(a, b) for i, a in enumerate(ms) for b in ms[i + 1:]]


def interactions_between(molecules: list[str]) -> list[Interaction]:
    return assess_pairs(molecule_pairs(molecules))[1]


# ------------------------------------------------------------------ drug catalog interface
class CuratedDrugCatalog:
    """The demo brand table behind the provider interface in `drug_catalog.py`."""

    async def lookup_brand(self, brand: str) -> DrugCatalogRecord | None:
        found = resolve(brand)
        if not found.resolved or found.brand is None:
            return None
        return DrugCatalogRecord(
            provider_id="sahay-curated-demo", brand=found.brand,
            ingredients=tuple(DrugIngredient(molecule, found.strength) for molecule in found.molecules),
            source_version="demo", license_id="unlicensed-demo-data")


@lru_cache(maxsize=1)
def drug_catalog() -> DrugCatalogService:
    spec = get_settings().drug_catalog_provider
    return DrugCatalogService(_load(spec) if spec else CuratedDrugCatalog())


def resolve_medicine(name: str) -> Resolved:
    """`resolve`, then the configured catalog provider for brands the demo table lacks.

    For synchronous callers on worker threads (the MCP tools).
    """
    if source := _client.get():
        return source.resolve(name)
    found = resolve(name)
    if found.resolved:
        return found
    try:
        record = asyncio.run(drug_catalog().lookup(name))
    except Exception as exc:  # noqa: BLE001 - unresolved is the safe answer
        log.error("drug catalog lookup failed: %s", type(exc).__name__)
        return found
    if record is None or not record.ingredients:
        return found
    strength = " / ".join(i.strength for i in record.ingredients if i.strength) or None
    return Resolved(name, record.brand, [i.molecule.strip().lower() for i in record.ingredients], strength, True)


RELATIONS: dict[str, str] = {
    "papa": "father", "dad": "father", "father": "father", "pitaji": "father", "appa": "father", "nanna": "father", "abbu": "father",
    "mom": "mother", "mother": "mother", "mummy": "mother", "maa": "mother", "amma": "mother", "ammi": "mother",
    "me": "self", "myself": "self", "my own": "self",
}
RELATION_RE = re.compile(r"\b(?:my\s+)?(" + "|".join(k for k in RELATIONS if k not in {"me", "myself", "my own"}) + r")(?:'s|’s|\b)", re.I)
