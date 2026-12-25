"""Named acts: "Brown Act" -> Gov. Code, §§ 54950–54963.

The list is `acts` in `names.json`. It is short and curated, so finding nothing
means only that the act is not on the list, never that there is no such act.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from ca_citations.codes import _NAMES


@dataclass(frozen=True)
class Act:
    name: str
    law_code: str
    citation: str
    """The whole act, in California Style Manual form."""
    places: tuple[str, ...]
    """Where it sits: the headings, or the sections, that make up the act."""
    aliases: tuple[str, ...]
    name_source: str
    """What the name rests on: the act's own naming clause, or practice."""
    checked: str
    """ISO date the citation and name were last checked against the codes."""


_ACTS: tuple[Act, ...] = tuple(
    Act(**{**act, "places": tuple(act["places"]), "aliases": tuple(act["aliases"])})
    for act in _NAMES["acts"]
)


def _normalize(name: str) -> str:
    """Lowercase, "&" as "and", punctuation to single spaces, no leading "the"."""
    flat = re.sub(r"[^a-z0-9]+", " ", name.lower().replace("&", " and ")).strip()
    return flat.removeprefix("the ")


def all_acts() -> tuple[Act, ...]:
    """Every act on the list, in file order."""
    return _ACTS


def find_acts(name: str) -> tuple[Act, ...]:
    """Every act that goes by exactly this name, ignoring case and punctuation.

    More than one when acts share a short form ("PRA" is the Public Records Act
    and the Political Reform Act). The caller should offer all of them.
    """
    wanted = _normalize(name)
    if not wanted:
        return ()
    return tuple(
        act for act in _ACTS if wanted in {_normalize(n) for n in (act.name, *act.aliases)}
    )
