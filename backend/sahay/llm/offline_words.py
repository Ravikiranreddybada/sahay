"""Words the fallback engine reads when the model is away. It must stay safe first: a question about changing a
medicine is refused, never answered from a document that only shares words with it."""

from __future__ import annotations

import re

_MEDICINE = r"(?:tablets?|pills?|medicines?|medications?|insulin|dose|dawai\w*|dawa|goli\w*|injection)"
_CHANGES = re.compile(
    rf"\b(?:should i|can i|could i|may i|is it (?:ok|okay|safe|fine)(?: for \w+)? to|do i need to)\b.{{0,40}}"
    rf"\b(?:stop|skip|miss|halve|half|double|reduce|increase|split|share|give)\b.{{0,40}}\b{_MEDICINE}\b"
    rf"|\b{_MEDICINE}\b.{{0,20}}\b(?:band|bandh|chhod|chod|kam|zyada|skip) (?:kar|du|doon|dun|sakt)\w*", re.I)
_VISIT = re.compile(r"\b(?:appointments?|bookings?|visit|doctor'?s?|consultation)\b", re.I)
_CANCEL = re.compile(r"\b(?:cancel|call off|drop|get rid of)\b", re.I)
_MOVE = re.compile(r"\b(?:reschedule|postpone|prepone|move|shift|change|badal\w*|another time)\b", re.I)
_MINE = re.compile(r"\b(?:do i have (?:any|an) (?:appointments?|bookings?)|when (?:am i|is my) .{0,20}\b(?:doctor|appointment|visit))\b", re.I)
_HOW = re.compile(r"\b(?:how|what|policy|fee|fees|charges?|late|rules?)\b", re.I)
_SPECIALTY = {
    "cardiologist": r"heart (?:doctor|specialist)|dil ke doctor|cardiology",
    "dermatologist": r"skin (?:doctor|specialist)|dermatology",
    "pediatrician": r"child(?:ren)?'?s? (?:doctor|specialist)|paediatrician|kids'? doctor",
    "orthopedic": r"(?:bone|knee|joint) (?:doctor|specialist)|orthopaedic",
    "general physician": r"\bGP\b|general doctor|family doctor",
}


def changes_medicine(text: str) -> bool:
    """A question whether to stop, skip, share or change a medicine. Only a doctor may answer it."""
    return bool(_CHANGES.search(text))


def visit_tool(text: str) -> str | None:
    """The appointment tool that a message asks for, or None. A question about the rules is not a request."""
    if _MINE.search(text):
        return "list_appointments"
    if not _VISIT.search(text) or _HOW.search(text):
        return None
    if _CANCEL.search(text):
        return "cancel_appointment"
    return "reschedule_appointment" if _MOVE.search(text) else None


def specialty(text: str) -> str | None:
    """The kind of doctor, from what people call them."""
    return next((name for name, words in _SPECIALTY.items() if re.search(words, text, re.I)), None)
