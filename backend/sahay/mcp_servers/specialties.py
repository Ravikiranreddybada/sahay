"""Everyday words for a doctor, and the specialty name that the records use.

A search for "heart doctor" found nothing, because the records say "cardiologist"; the assistant then told the
person that there was no such doctor. A word that is not in this list is never guessed: "heart surgeon" is not a cardiologist.
"""

from __future__ import annotations

import re

_WORDS: dict[str, tuple[str, ...]] = {
    "cardiologist": ("heart", "cardiac", "cardiology"),
    "dermatologist": ("skin", "dermatology"),
    "pediatrician": ("child", "children", "childrens", "kids", "baby", "pediatric", "pediatrics", "paediatrician", "paediatric", "paediatrics"),
    "gynecologist": ("gynaecologist", "gynecology", "gynaecology", "gynae"),
    "orthopedic": ("bone", "bones", "joint", "orthopaedic", "orthopedics", "orthopaedics", "orthopedist", "orthopaedist"),
    "general physician": ("gp", "family", "general", "physician"),
    "ent": ("ear", "nose", "throat"),
    "psychiatrist": ("psychiatry", "psychiatric"),
    "dentist": ("teeth", "tooth", "dental"),
}
_STANDARD = {word: name for name, words in _WORDS.items() for word in (*words, name)}
_FILLER = frozenset({"a", "an", "the", "my", "and", "doctor", "doctors", "dr", "specialist", "specialists"})


def standard_specialty(said: str) -> str:
    """The name in the records, or the same words in small letters when they are unknown or name two specialties."""
    low = " ".join(said.lower().split())
    if low in _WORDS:
        return low
    words = [w for w in re.findall(r"[a-z]+", low.replace("'", "").replace("’", "")) if w not in _FILLER]
    found = {_STANDARD.get(w, "") for w in words}
    return found.pop() if len(found) == 1 and "" not in found else low
