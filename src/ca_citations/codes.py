"""California law-code names, abbreviations, and shorthand.

The forms live in `names.json`, beside this file, so that tools in other
languages can read the same list. For each code:

  title, csm, bluebook, other_names   ordinary forms, read anywhere
  acronyms       "GC", "H&S": read where someone is naming a code, and in
                 running text only in capitals directly before a section
                 marker, because "GC" may be a general contractor
                 (scanner._shorthand_ok)
  short_names    "Fish & Game": read only where someone is naming a code
  warn           forms above that resolve at medium confidence, so that the
                 parser says how it read them ("CC", "PC", "GC")

`ambiguous` holds forms that two codes share about equally ("EC"). They never
resolve: `parse` says which codes they could mean and `scan` leaves them out.
`acts` is read by `ca_citations.acts`.

Lookup is case-insensitive and ignores whitespace, periods, and the difference
between "&" and "and". Callers pass the raw code-name token (the run of words
before the section marker) and `resolve_code` strips the noise.

Sources: the Legislature's PUBINFO codes table (the `law_code` values),
California Style Manual (4th ed.), and Bluebook T1.3.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from importlib.resources import files
from typing import Any, Literal

Confidence = Literal["high", "medium", "low"]
ShorthandKind = Literal["acronym", "short name"]

@dataclass(frozen=True)
class CodeEntry:
    law_code: str
    title: str
    confidence: Confidence


# Words to strip from the candidate code-name before lookup. "Cal." and
# "California" are the common "of California" markers; "the" handles spelled-out
# forms like "the Civil Code"; "of" makes "Code of Civil Procedure" and "Code
# Civ. Proc." differ only in abbreviation, not in shape.
_NOISE_WORDS = {"cal", "california", "the", "of"}

# Conjunction inside a code name. "&" and "and" are interchangeable ("Bus. &
# Prof." / "Bus. and Prof." / "Bus. Prof."), so both are dropped — but only
# BETWEEN two other words. A leading or trailing "and" is kept, so it fails the
# lookup: in prose, "the Civil Code and section 1714 of the Penal Code" must not
# let the scanner's backward walk read "Civil Code and" as a code name.
_CONJUNCTIONS = {"and"}

_NORMALIZE_RE = re.compile(r"[^\w&]+", re.UNICODE)


def _normalize(text: str) -> str:
    """Lowercase, strip punctuation, drop noise words, collapse whitespace.

    Examples:
      "Cal. Civ. Code"           -> "civ code"
      "California Civil"         -> "civil"
      "Civ. Proc. Code,"         -> "civ proc code"
      "Bus. & Prof. Code"        -> "bus prof code"
      "Business and Professions" -> "business professions"
      "Code of Civil Procedure"  -> "code civil procedure"
    """
    text = text.lower()
    # Strip apostrophes (curly + straight) so "gov't" becomes "govt", not "gov t".
    text = text.replace("\u2019", "").replace("'", "")
    # "&" becomes the word "and" so it obeys the interior-only rule below.
    text = text.replace("&", " and ")
    text = _NORMALIZE_RE.sub(" ", text)
    parts = [w for w in text.split() if w and w not in _NOISE_WORDS]
    if len(parts) > 2:
        parts = [parts[0]] + [w for w in parts[1:-1] if w not in _CONJUNCTIONS] + [
            parts[-1]
        ]
    return " ".join(parts)


_NAMES: dict[str, Any] = json.loads(
    files("ca_citations").joinpath("names.json").read_text(encoding="utf-8")
)

# Every form in names.json run through _normalize, so a form spelled "Fish and
# Game Code" and a citation spelled "Fish & Game Code" land on the same string.
_LOOKUP: dict[str, CodeEntry] = {}
_SHORTHAND_KIND: dict[str, ShorthandKind] = {}


def _load_codes() -> None:
    for code in _NAMES["codes"]:
        ordinary = [code["title"], code["csm"], code["bluebook"], *code["other_names"]]
        for form in [*ordinary, *code["acronyms"], *code["short_names"]]:
            entry = CodeEntry(
                code["law_code"],
                code["title"],
                "medium" if form in code["warn"] else "high",
            )
            key = _normalize(form)
            if _LOOKUP.setdefault(key, entry) != entry:  # pragma: no cover
                raise RuntimeError(f"two codes, or two confidences, claim {form!r}")
            if form in code["acronyms"]:
                _SHORTHAND_KIND[key] = "acronym"
            elif form in code["short_names"]:
                _SHORTHAND_KIND[key] = "short name"


_load_codes()

# The table's name before names.json. At least one tool imports it to list the
# code titles; `code_titles` is the public way to do that.
_CANONICAL = _LOOKUP

_BY_LAW_CODE: dict[str, CodeEntry] = {
    code["law_code"]: CodeEntry(code["law_code"], code["title"], "high")
    for code in _NAMES["codes"]
}
_AMBIGUOUS: dict[str, tuple[CodeEntry, ...]] = {
    _normalize(form): tuple(_BY_LAW_CODE[c] for c in law_codes)
    for form, law_codes in _NAMES["ambiguous"].items()
}

# One-word forms that resolve when "Code" is omitted ("Penal 187").
_BARE_TITLE_WORDS = {
    "civil", "penal", "vehicle", "evidence", "family", "labor", "education",
    "elections", "insurance", "commercial", "corporations", "probate", "water",
    "government",
}


def resolve_code(raw: str) -> CodeEntry | None:
    """Resolve a raw code-name token (run of words before the section marker).

    Returns None if no match, or if the form is ambiguous (`ambiguous_codes`
    says which codes it could mean). Caller is responsible for surfacing a warning
    based on entry.confidence.
    """
    norm = _normalize(raw)
    if not norm:
        return None
    if norm in _LOOKUP:
        return _LOOKUP[norm]
    # Heuristic: single-word collapse — "civil" alone resolves to CIV, "penal"
    # alone to PEN, etc.
    if norm in _BARE_TITLE_WORDS:
        return _LOOKUP.get(f"{norm} code")
    return None


def shorthand_kind(raw: str) -> ShorthandKind | None:
    """Is this code name lawyers' shorthand, safe only where someone is naming
    a code? None for an ordinary name or abbreviation, or an unknown one."""
    return _SHORTHAND_KIND.get(_normalize(raw))


def ambiguous_codes(raw: str) -> tuple[CodeEntry, ...]:
    """The codes a deliberately unresolved form could mean ("EC": Evidence or
    Education). Empty for every other form, resolved or not."""
    return _AMBIGUOUS.get(_normalize(raw), ())


def code_titles() -> dict[str, str]:
    """law_code -> title for every code and the Constitution ("GOV" ->
    "Government Code"), in file order."""
    return {law_code: entry.title for law_code, entry in _BY_LAW_CODE.items()}


def all_canonical_keys() -> list[str]:
    """Return all known canonical lookup keys (for tests / introspection)."""
    return sorted(_LOOKUP)
