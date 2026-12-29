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

# [0-9], not \d: Python's \d also matches digits from other scripts.
_SECTION = re.compile(r"[0-9]+(?:\.[0-9]+)*[¼½¾]?[A-Za-z]{0,2}")
# A Roman numeral from I to XXXIX, then a letter with or without a space. The
# letters stop at H so that "XIIII" is not read as "XIII I". C and D are left
# out of the numeral so that "XIIID" is "XIII D".
_ARTICLE = re.compile(r"(?P<numeral>(?=[XVI])X{0,3}(?:IX|IV|V?I{0,3}))\s*(?P<letter>[A-H]?)")
# "SEC. 6.", "SECTION 1.", "Sec. 7." in the State's constitutional rows.
# Only before a number: "SEC. XIII D" is damaged, not a whole article.
_SECTION_WORD = re.compile(r"^(?:section|sec\.)\s*(?=[0-9])", re.IGNORECASE)
# "XIII D-6": article and section in one field. "XIII D" alone: a whole article.
_JOINED = re.compile(r"(?P<article>[IVX]+\s*[A-H]?)(?:-(?P<section>[0-9].*))?", re.IGNORECASE)


class AuthorityKey(NamedTuple):
    """`article` is '' for a code; `section_num` is '' for a whole article."""

    law_code: str
    section_num: str
    article: str


def _article(raw: str) -> str:
    """The article as the State writes it: "XIIID" and "xiii d" are "XIII D"."""
    m = _ARTICLE.fullmatch(raw.strip().upper())
    if m is None:
        raise ValueError(f"not a constitutional article: {raw!r}")
    return f"{m['numeral']} {m['letter']}".strip()


def authority_key(
    law_code: str, section_num: str | None, article: str | None = None
) -> AuthorityKey:
    """The shared key for a provision as some source stores it.

    Raises ValueError for anything that is not a well-formed key, rather than
    guessing. Accepts its own output unchanged.
    """
    if not isinstance(law_code, str):
        raise ValueError(f"not text: {law_code!r}")
    for value in (section_num, article):
        if value is not None and not isinstance(value, str):
            raise ValueError(f"not text: {value!r}")
    code = law_code.strip()
    if code not in LAW_CODES:
        raise ValueError(f"not a California law code: {law_code!r}")

    section = (section_num or "").strip()
    whole_article = not section
    if section.startswith("[") and section.endswith(("]", "].")):
        section = section.removesuffix(".")[1:-1].strip()

    art = ""
    if code == CONSTITUTION:
        art = _article(article) if article and article.strip() else ""
        section = _SECTION_WORD.sub("", section)
        joined = _JOINED.fullmatch(section)
        if joined:
            named = _article(joined["article"])
            if art and art != named:
                raise ValueError(f"two articles: {article!r} and {section_num!r}")
            art, section = named, joined["section"] or ""
            whole_article = not section
        if not art:
            raise ValueError(f"a constitutional provision needs its article: {article!r}")
    # For a code, `article` is a heading the section sits under, not part of
    # its identity, so it is dropped.

    section = section.removesuffix(".")
    if whole_article and code == CONSTITUTION:
        return AuthorityKey(code, "", art)
    if not _SECTION.fullmatch(section):
        raise ValueError(f"not a section number: {section_num!r}")
    return AuthorityKey(code, section, art)


def shared_cases() -> dict[str, Any]:
    """The standard's test cases, as shipped with this package."""
    text = files("ca_citations").joinpath("authority_key_cases.json").read_text("utf-8")
    cases: dict[str, Any] = json.loads(text)
    return cases
