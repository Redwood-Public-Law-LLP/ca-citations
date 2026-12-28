"""The shared key for a California statute or constitutional provision.

`docs/AUTHORITY_KEY.md` is the standard; this is its reference implementation.
`authority_key_cases.json`, beside this file, holds the test cases, for a
project in any language to run against its own code.

A key names a provision, not a version of it, and is no evidence that the
provision exists or is current.
"""

from __future__ import annotations

import json
import re
from importlib.resources import files
from typing import Any, NamedTuple

from ca_citations.codes import _CANONICAL

CONSTITUTION = "CONS"
LAW_CODES: frozenset[str] = frozenset(e.law_code for e in _CANONICAL.values())

_SECTION = re.compile(r"\d+(?:\.\d+)*[¼½¾]?[A-Za-z]{0,2}")
_ARTICLE = re.compile(r"[IVXLCDM]+(?: [A-Z])?")
# "SEC. 6.", "SECTION 1.", "Sec. 7." in the State's constitutional rows.
_SECTION_WORD = re.compile(r"^(?:section|sec\.)\s*", re.IGNORECASE)
# "XIII D-6": article and section in one field. "XIII D" alone: a whole article.
_JOINED = re.compile(r"(?P<article>[IVXLCDM]+(?: [A-Z])?)(?:-(?P<section>\d.*))?")


class AuthorityKey(NamedTuple):
    """`article` is '' for a code; `section_num` is '' for a whole article."""

    law_code: str
    section_num: str
    article: str


def authority_key(
    law_code: str, section_num: str | None, article: str | None = None
) -> AuthorityKey:
    """The shared key for a provision as some source stores it.

    Raises ValueError for anything that is not a well-formed key, rather than
    guessing. Accepts its own output unchanged.
    """
    code = law_code.strip()
    if code not in LAW_CODES:
        raise ValueError(f"not a California law code: {law_code!r}")

    section = (section_num or "").strip()
    if section.startswith("[") and section.endswith("]"):
        section = section[1:-1].strip()

    art = ""
    if code == CONSTITUTION:
        art = " ".join((article or "").split()).upper()
        section = _SECTION_WORD.sub("", section)
        joined = _JOINED.fullmatch(section)
        if joined:
            if art and art != joined["article"]:
                raise ValueError(f"two articles: {article!r} and {section_num!r}")
            art, section = joined["article"], joined["section"] or ""
        if not _ARTICLE.fullmatch(art):
            raise ValueError(f"a constitutional provision needs its article: {article!r}")
    # For a code, `article` is a heading the section sits under, not part of
    # its identity, so it is dropped.

    section = section.removesuffix(".")
    if not section and code == CONSTITUTION:
        return AuthorityKey(code, "", art)
    if not _SECTION.fullmatch(section):
        raise ValueError(f"not a section number: {section_num!r}")
    return AuthorityKey(code, section, art)


def shared_cases() -> dict[str, Any]:
    """The standard's test cases, as shipped with this package."""
    text = files("ca_citations").joinpath("authority_key_cases.json").read_text("utf-8")
    cases: dict[str, Any] = json.loads(text)
    return cases
