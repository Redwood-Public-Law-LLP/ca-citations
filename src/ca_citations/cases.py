"""California case citations: the Official Reports and the two unofficial
reporters that carry California opinions.

`case_cites(text)` finds every full reporter citation ("volume reporter page")
in prose and gives its parts, with the reporter in California Style Manual
(4th ed.) form. Covered, in every series to date:

* California Reports (the Supreme Court): Cal., Cal.2d, Cal.3d, Cal.4th, Cal.5th
* California Appellate Reports (the Courts of Appeal): Cal.App. through
  Cal.App.5th
* The appellate division supplements: Cal.App.Supp., and Cal.App.2d Supp.
  through Cal.App.5th Supp.
* California Reporter: Cal.Rptr., Cal.Rptr.2d, Cal.Rptr.3d
* Pacific Reporter: P., P.2d, P.3d (which also carries other states)

The Style Manual's own list stops at the fourth series of the Official Reports
because the 4th edition was published in 2000; the fifth series (Cal.5th,
Cal.App.5th) began later and is cited the same way.

Spacing is not significant: "117 Cal.App.5th 388", "117 Cal. App. 5th 388", and
"308 Cal. Rptr.3d 822" are all read. CourtListener writes the supplement as
"Cal. App. Supp. 4th"; that order is read too and given the Style Manual's.

Only full citations are found. A short form ("5 Cal.5th at p. 944"), a case
name, "supra," and "Id." are not: each needs context this function does not
read. Nothing here says a cited case exists, is published, or is good law.
"""

from __future__ import annotations

import re
from typing import Literal

from pydantic import BaseModel, Field

Court = Literal["supreme", "appeal", "appellate_division"]

_ORD4 = r"2d|3d|4th|5th"
_ORD2 = r"2d|3d"

# Most specific first: a rejected alternative must not consume a longer one.
# Each alternative names its own ordinal group (Python forbids repeated names).
_REPORTER = (
    rf"(?P<supp>Cal\.?\s*App\.?\s*(?:(?P<so1>{_ORD4})\s*Supp\.?|Supp\.?\s*(?P<so2>{_ORD4})?))"
    rf"|(?P<app>Cal\.?\s*App\.?\s*(?P<ao>{_ORD4})?)"
    rf"|(?P<rptr>Cal\.?\s*Rptr\.?\s*(?P<ro>{_ORD2})?)"
    rf"|(?P<cal>Cal\.?\s*(?P<co>{_ORD4})?)"
    rf"|(?P<pac>P\.\s*(?P<po>{_ORD2})?)"
)

# A pinpoint is a page after a comma, unless a reporter follows it, in which
# case the number is the next citation's volume ("35 Cal.App.5th 531, 247
# Cal.Rptr.3d 496"). (?!\d) stops a shorter match backing into that volume.
CASE_RX = re.compile(
    r"(?<![\w.])(?P<volume>\d{1,4})\s*"
    rf"(?:{_REPORTER})"
    r"\s*(?P<page>\d{1,5})(?![\w])"
    r"(?:,\s*(?:p\.\s*)?(?P<pin>\d{1,5}(?:\s*[-\u2013]\s*\d{1,5})?)(?!\d)"
    r"(?!\s*(?:Cal\b|Cal\.|P\.)))?"
)


class CaseCite(BaseModel):
    """One full reporter citation to a California opinion (or, for P., to any
    opinion that reporter carries)."""

    raw: str = Field(..., description="The citation as written, without the pinpoint.")
    volume: int
    reporter: str = Field(..., description="California Style Manual form, e.g. 'Cal.App.5th'.")
    page: int
    pinpoint: str | None = Field(None, description="The pinpoint page or range, as written.")
    start: int
    end: int = Field(..., description="End of `raw` in the text (the pinpoint is not included).")
    official: bool = Field(
        ..., description="True for the Official Reports (Cal. and Cal.App. series).")
    court: Court | None = Field(
        None, description="The court the reporter belongs to; None for Cal.Rptr. and P., "
                          "which carry more than one.")

    @property
    def cite(self) -> str:
        """'117 Cal.App.5th 388'."""
        return f"{self.volume} {self.reporter} {self.page}"


def _reporter(m: re.Match[str]) -> tuple[str, bool, Court | None]:
    if m.group("supp") is not None:
        o = m.group("so1") or m.group("so2")
        return (f"Cal.App.{o} Supp." if o else "Cal.App.Supp."), True, "appellate_division"
    if m.group("app") is not None:
        return f"Cal.App.{m.group('ao') or ''}", True, "appeal"
    if m.group("rptr") is not None:
        return f"Cal.Rptr.{m.group('ro') or ''}", False, None
    if m.group("cal") is not None:
        return f"Cal.{m.group('co') or ''}", True, "supreme"
    return f"P.{m.group('po') or ''}", False, None


def case_cites(text: str) -> list[CaseCite]:
    """Every full California case citation in `text`, in order."""
    out: list[CaseCite] = []
    for m in CASE_RX.finditer(text):
        reporter, official, court = _reporter(m)
        out.append(CaseCite(
            raw=text[m.start():m.end("page")], volume=int(m.group("volume")),
            reporter=reporter, page=int(m.group("page")), pinpoint=m.group("pin"),
            start=m.start(), end=m.end("page"), official=official, court=court))
    return out
