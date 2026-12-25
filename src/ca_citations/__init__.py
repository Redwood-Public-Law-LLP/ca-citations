"""California citation finding and parsing.

Two layers:

* **Core** (`codes`, `models`, `parser`, `scanner`): California code and
  Constitution citations. `parser.parse` reads one citation string;
  `scanner.scan` finds every citation in prose, including context-derived ones
  (`Id.`, the document's "further statutory references" note, carry-forward),
  each marked by `attribution` so a caller can decide what to trust.
* **Extraction** (`extra`, `context`, `reporter`, `extract`): forms the core
  does not cover (CCR, AG opinions, "Sections X to Y, inclusive"), the verbatim
  quotation or parenthetical after a cite, and `extract.extract`, which
  deduplicates on (code, section) for a citation index and keeps only
  citations whose code is named in the text (or, when the caller asks with
  `include_declared`, named by the document's own default-code note, labeled).

* **Case citations** (`cases`): `cases.case_cites` finds full reporter
  citations to California opinions (Cal. through Cal.5th, Cal.App. through
  Cal.App.5th and the supplements, Cal.Rptr., P.) and gives each in California
  Style Manual form. Separate from `extract`, whose output it does not change.

* **Names** (`names.json`): the shared list of code names, shorthand, and named
  acts. `codes` reads the code names; `acts.find_acts` looks up an act by name.

Consolidated 2026-11-07 from two copies that had drifted apart.
"""

from ca_citations.acts import Act, all_acts, find_acts
from ca_citations.cases import CaseCite, case_cites
from ca_citations.extract import ExtractedCite, extract
from ca_citations.models import ParsedCitation, SpannedCitation
from ca_citations.parser import CitationParseError, parse, try_parse
from ca_citations.scanner import scan

__all__ = [
    "Act",
    "CaseCite",
    "CitationParseError",
    "ExtractedCite",
    "ParsedCitation",
    "SpannedCitation",
    "all_acts",
    "case_cites",
    "extract",
    "find_acts",
    "parse",
    "scan",
    "try_parse",
]
