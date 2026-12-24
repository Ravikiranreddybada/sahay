"""What an organisation may choose about its report. The locked parts are not in here on purpose."""

from __future__ import annotations

from collections.abc import Collection
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from .sections import SECTIONS
from .words import Language, Reader


class Template(BaseModel):
    """Sections in the order they are printed, the language of the fixed words, and who reads it."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    sections: tuple[str, ...] = Field(min_length=1, max_length=len(SECTIONS))
    language: Language = "en"
    reader: Reader = "patient"

    @field_validator("sections")
    @classmethod
    def _known_once(cls, value: tuple[str, ...]) -> tuple[str, ...]:
        if unknown := set(value) - set(SECTIONS):
            raise ValueError(f"unknown section: {', '.join(sorted(unknown))}")
        if len(set(value)) != len(value):
            raise ValueError("a section can be used once")
        return value


# organisation type -> (title, template)
DEFAULTS: dict[str, tuple[str, Template]] = {
    "hospital": ("visit_summary", Template(sections=("appointment", "medicines", "interactions", "labs", "questions"))),
    "clinic": ("family_visit", Template(sections=("appointment", "medicines", "vaccines", "questions"))),
    "diagnostics": ("lab_trends", Template(sections=("results",))),
    "insurance": ("claim_summary", Template(sections=("claims", "documents", "next_steps"))),
}


def default_for(kind: str, usable: Collection[str] | None = None) -> Template:
    """The default of this type. A live client gets only the sections that it has a data source for; when it has
    none of them the sections stay, and each one says that it has no source."""
    template = DEFAULTS[kind][1]
    kept = template.sections if usable is None else tuple(s for s in template.sections if set(SECTIONS[s].tools) & set(usable))
    return template.model_copy(update={"sections": kept or template.sections})


def title_for(kind: str) -> str:
    return DEFAULTS[kind][0]


def chosen(kind: str, saved: dict[str, Any] | None, usable: Collection[str] | None = None) -> Template:
    """The saved choice, or the default when nothing is saved or a saved section no longer exists."""
    if not saved:
        return default_for(kind, usable)
    try:
        return Template.model_validate(saved)
    except ValidationError:
        return default_for(kind, usable)
