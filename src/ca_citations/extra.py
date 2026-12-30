"""Pattern extractors that run beside the scanner in `extract`.

Written in 2026-09 for an index of advisory opinions, when the scanner lacked
several of these forms; consolidated here 2026-11-07. Since then the scanner has learned plural
lists, dash and "to ... inclusive" ranges, "commencing with", and Constitution
cites in prose, so for those forms these extractors are now a second pass:
`extract` merges overlapping matches of one (code, section) into a single
occurrence. CCR and AG-opinion citations exist only here.

**Section ranges.** "Sections 81000 to 91015, inclusive, of the Government
Code" — the Political Reform Act is routinely described this way. The pattern
was ported from an earlier TypeScript implementation. We record the FIRST
section of the range ("link first only"): storing every
section in a 10,000-section range would drown the citations table. The scanner
follows the same rule (`SpannedCitation.range_end`).

**"Chapter N (commencing with Section M)".** The standard California way of
naming a chapter. Ported from `RE_COMMENCING`. We record section M.

**Plural section lists and dash ranges.** In 2026-09 the scanner dropped every
plural reference, which cost 70% of the advisory-opinion index its citations:

    "Penal Code sections 330a and 330.1"
    "Health and Safety Code sections 8961.2 and 8961.3"
    "sections 9220.5 and 9221 of the Business and Professions Code"
    "Welfare and Institutions Code sections 4620-4636"   (en dash)
    "Gov. Code sections 54950-54962"                     (hyphen)

The scanner handles all five now; this extractor is
kept as a cross-check and for its corpus-default (`-bare`) pass.

**Constitutional provisions.** "article XIII A, section 1(b)" and the
run-together "article XIIIA". Proposition 13 and Proposition 218 are daily work
for California public agencies.

**California Code of Regulations.** FPPC advice letters cite 2 CCR § 18700
et seq. constantly, and AG opinions cite title 14 (CEQA Guidelines) regularly.
Patterns lifted from a CCR verification script, which is also a tool that can
VERIFY these — so unlike an unrecognized code, a CCR cite we extract is
checkable. Stored with
code `CCR-<title>`.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from ca_citations.codes import resolve_code
from ca_citations.reporter import REPORTER_RX, is_known
from ca_citations.scanner import (
    _FRACTION_AFTER_RE,
    _walk_backward_for_code,
    footnote_against_number,
    is_federal_constitution,
    not_a_california_number,
)

# --- California Code of Regulations -----------------------------------------
# Lifted from the CCR verification script. Three orderings occur in practice:
#   "14 CCR § 15332" / "14 Cal. Code Regs. § 15332" / "14 CA ADC § 15332"
#   "Cal. Code Regs., tit. 14, § 15332"
#   "tit. 14, § 15332"

_CCR_TITLE_FIRST = re.compile(
    r"""(?P<title>\d{1,2})\s*
        (?:C\.?C\.?R\.?|CCR|CA\s+ADC|Cal\.?\s*Code\s*Regs?\.?)\s*,?\s*
        (?:tit\.?\s*(?P=title)\s*,?\s*)?
        (?:§+|sec(?:tion)?s?\.?)\s*
        (?P<section>\d+(?:\.\d+)*[a-zA-Z]?)
    """,
    re.VERBOSE | re.IGNORECASE,
)
_CCR_CODE_FIRST = re.compile(
    r"""(?:Cal\.?\s*Code\s*Regs?\.?|C\.?C\.?R\.?|CCR|CA\s+ADC)\s*,?\s*
        tit\.?\s*(?P<title>\d{1,2})\s*,?\s*
        (?:§+|sec(?:tion)?s?\.?)\s*
        (?P<section>\d+(?:\.\d+)*[a-zA-Z]?)
    """,
    re.VERBOSE | re.IGNORECASE,
)
# Spelled out, as FPPC documents write it: "California Code of Regulations,
# title 2, section 18420.1" / "Code of Regulations, title 2, section 18420.1".
# Neither abbreviated pattern above admits the words "title" or "of
# Regulations", so this form was invisible until the FPPC load (2026-09-05).
_CCR_SPELLED = re.compile(
    r"""(?:California\s+)?Code\s+of\s+Regulations\s*,?\s*
        title\s+(?P<title>\d{1,2})\s*,?\s*
        (?:§+|sec(?:tion)?s?\.?)\s*
        (?P<section>\d+(?:\.\d+)*[a-zA-Z]?)
    """,
    re.VERBOSE | re.IGNORECASE,
)
_CCR_PATTERNS = (_CCR_CODE_FIRST, _CCR_TITLE_FIRST, _CCR_SPELLED)

# --- Statutory ranges and chapter references --------------------------------
# Ported from the earlier TypeScript patterns. CODE_NAME there is capitalized words
# ending in "Code"; we reuse codes.resolve_code to decide whether the captured
# name is one we know, which also declines "California Code of Regulations"
# (its name does not end in a bare "Code" the resolver recognizes).

_SECTION_NUM = r"\d+(?:\.\d+)*[a-zA-Z]?"
_CODE_NAME = r"(?:California\s+)?[A-Z][\w.&'-]*(?:\s+[\w.&'-]+)*?\s+Code"

_RANGE = re.compile(
    rf"Sections?\s+(?P<first>{_SECTION_NUM})\s+(?:to|through)\s+(?P<last>{_SECTION_NUM})"
    rf"(?:,?\s+inclusive)?(?:,?\s+of\s+the\s+(?P<code>{_CODE_NAME}))?",
    re.IGNORECASE,
)

_COMMENCING = re.compile(
    # The opener is optional and the marker may be "§": AG opinions write both
    # "Chapter 4 (commencing with Section 87100)" and the bare
    # "(commencing with § 500)".
    rf"(?:[Cc]hapter\s+(?P<chapter>\d+(?:\.\d+)?)\s*)?"
    rf"\(\s*commencing\s+with\s+(?:[Ss]ection|§)\s*(?P<section>{_SECTION_NUM})\s*\)"
    rf"(?:\s+of\s+(?:(?:Part|Division|Title|Chapter|Article)\s+[\w.]+\s+of\s+)*"
    rf"the\s+(?P<code>{_CODE_NAME}))?",
)


# --- Attorney General opinion citations (the in-corpus graph) --------------
#
# "62 Ops.Cal.Atty.Gen. 822" and its five observed typo variants. Same
# whitelist approach as the index parser: match the shape loosely, then verify
# the reporter token against known spellings rather than loosening the regex
# until it accepts anything.
#
# freelawproject/reporters-db carries this reporter too ("Ops.Cal.Atty.Gen.",
# cite_type "specialty"), which is why eyecite can read AG citations out of the
# box. We keep our own matcher because it already handles OAG's typos, which a
# canonical reporter database has no reason to.

_AG_CITE = re.compile(
    rf"(?P<volume>\d{{1,3}})\s*(?P<reporter>{REPORTER_RX})\s*(?P<page>\d{{1,4}})\b"
)

# Page-break furniture. When a citation spans a page break, pymupdf interleaves
# the running footer -- a footnote number plus the opinion's own file number --
# into the middle of it:
#
#   "...as does a member of a city council (37 2. 90-892 Ops.Cal.Atty.Gen. 21..."
#                                              ^^^^^^^^^ injected footer
#
# The real citation is 37 Ops.Cal.Atty.Gen. 21; without stripping this, "892"
# reads as the volume. Observed 14 times in the corpus, all yielding impossible
# volumes -- so the damage was lost citations, not false ones, but they are
# recoverable. The same artifact can split a statutory citation, so this is
# worth doing before any extraction, not just this one.
_PAGE_FURNITURE = re.compile(r"\b\d{1,2}\.\s*\d{2}-\d{3,4}\s+(?=[A-Za-z])")


def strip_page_furniture(text: str) -> str:
    """Remove interleaved running-footer text from extracted PDF prose."""
    return _PAGE_FURNITURE.sub("", text)


@dataclass(frozen=True)
class AgCite:
    """One occurrence of an AG opinion citation, with where it sat."""

    volume: int
    page: int
    # Span in the page-furniture-stripped text, so the caller can look at what
    # follows the citation -- an explanatory parenthetical, if there is one.
    start: int
    end: int


def find_ag_citations(text: str) -> list[AgCite]:
    """Return every AG opinion citation occurrence in `text`.

    NOT deduplicated: one entry per occurrence, because the caller counts them
    to get the `depth` figure, mirroring CourtListener's OpinionsCited.depth.
    """
    out: list[AgCite] = []
    for m in _AG_CITE.finditer(strip_page_furniture(text)):
        if is_known(m.group("reporter")):
            out.append(
                AgCite(int(m.group("volume")), int(m.group("page")), m.start(), m.end())
            )
    return out


# --- Plural section lists and dash ranges -----------------------------------

# A run of section numbers joined by commas, "and"/"or", or a dash. Section
# numbers may carry a letter suffix (Penal Code 330a) and decimal parts.
_NUM = r"\d+(?:\.\d+)*[a-zA-Z]{0,2}"
_NUM_LIST = rf"{_NUM}(?:\s*(?:,|and|or|through|to|[-\u2010-\u2015])\s*{_NUM})*"

_SECTION_LIST = re.compile(
    rf"(?:§§?|\bsections?\b|\bsecs?\.)\s*(?P<nums>{_NUM_LIST})",
    re.IGNORECASE,
)
# A dash between two numbers means a range: record the first only, as with
# _RANGE. A comma or "and" means a list: record every member.
_DASH = re.compile(r"[-\u2010-\u2015]|\bto\b|\bthrough\b", re.IGNORECASE)
_SPLIT = re.compile(r"\s*(?:,|\band\b|\bor\b)\s*", re.IGNORECASE)

# "of the <Code>" trailing a section reference.
_TRAILING_CODE = re.compile(rf"^[\s,]*(?:of\s+)?(?:the\s+)?(?P<code>{_CODE_NAME})",
                            re.IGNORECASE)

# --- California Constitution ------------------------------------------------
# "article XIII A, section 1(b)", "article XIIIA", "art. XIII D, § 6".
_ROMAN = r"[IVXL]+(?:\s*[A-D])?"

# Two guards, both learned from false positives in the live corpus:
#
# 1. The spelled-out "article" must be followed by WHITESPACE, never a period.
#    "...prescribed by this article. If after readvertising..." was matching as
#    "article I" -- the sentence-ending period read as an abbreviation dot and
#    the next word's leading "I" read as a Roman numeral. The abbreviated
#    "art." keeps its period, because there the period IS the abbreviation.
# 2. A trailing \b after the numeral. Without it, "article. It is not the
#    intent" yields "I" from "It". With it, the numeral must end at a real
#    word boundary, so "If"/"It"/"In" can no longer contribute an "I".
#
# "Article" may be capitalized, as at the start of a sentence, and so may
# "Section". The numeral must be capitals.
_CONST = re.compile(
    rf"\b(?:[Aa]rticle\s+|[Aa]rts?\.\s*)(?P<article>{_ROMAN})\b"
    rf"(?:\s*,?\s*(?:§+|[Ss]ec(?:tion)?s?\.?)\s*(?P<section>\d+(?:\.\d+)*))?",
)


@dataclass(frozen=True)
class ExtraCite:
    code: str          # 'GOV', 'CCR-14', ...
    section: str
    form: str          # 'ccr' | 'range' | 'commencing'
    verifiable: bool   # can a verification tool check it?
    raw: str
    # Character span of the match in the text it was found in. Needed because
    # depth counts OCCURRENCES (overlapping matches from two extractors are one
    # occurrence, not two), and because a quotation or an explanatory
    # parenthetical is identified by what follows the citation -- see
    # shared/citations/context.py.
    start: int = 0
    end: int = 0


def find_ccr(text: str) -> list[ExtraCite]:
    """CCR cites. `verifiable=True`, except titles 6 and 24 (see find_ccr)."""
    out: dict[tuple[str, str], ExtraCite] = {}
    for pat in _CCR_PATTERNS:
        for m in pat.finditer(text):
            title = int(m.group("title"))
            # Title 6 is empty and Title 24 is published separately; the CCR
            # skill cannot verify either, so flag them honestly.
            key = (f"CCR-{title}", m.group("section"))
            out.setdefault(
                key,
                ExtraCite(
                    code=key[0], section=key[1], form="ccr",
                    verifiable=title not in (6, 24), raw=m.group(0).strip(),
                    start=m.start(), end=m.end(),
                ),
            )
    return list(out.values())


def find_ranges(text: str, default_code: str | None = None) -> list[ExtraCite]:
    """Section ranges. Records the FIRST section only -- see module docstring."""
    out: list[ExtraCite] = []
    for m in _RANGE.finditer(text):
        code = _resolve(m.group("code"), default_code)
        if code:
            out.append(
                ExtraCite(code=code, section=m.group("first"), form="range",
                          verifiable=True, raw=m.group(0).strip(),
                          start=m.start(), end=m.end())
            )
    return out


def find_commencing(text: str, default_code: str | None = None) -> list[ExtraCite]:
    """'Chapter N (commencing with Section M)'. Records section M.

    The code name can sit on either side of the parenthetical:

        "Chapter 4 (commencing with Section 87100) of the Government Code"
        "the Harbors and Navigation Code (commencing with § 500)"

    so a trailing "of the X Code" is tried first and a backward walk second.
    """
    out: list[ExtraCite] = []
    for m in _COMMENCING.finditer(text):
        code = _resolve(m.group("code"), None)
        if code is None:
            code = _explicit_code_before(text, m.start())
        if code is None:
            code = default_code
        if code:
            out.append(
                ExtraCite(code=code, section=m.group("section"), form="commencing",
                          verifiable=True, raw=m.group(0).strip(),
                          start=m.start(), end=m.end())
            )
    return out


def find_section_lists(text: str, default_code: str | None = None) -> list[ExtraCite]:
    """Plural section references and dash ranges. See the module docstring.

    `default_code` is used only when no code name can be found before or after
    the list -- the same rule as the scanner's `default_law_code`. The caller
    (extract) is responsible for confining default-attributed sections to a
    range it can justify.
    """
    out: list[ExtraCite] = []
    for m in _SECTION_LIST.finditer(text):
        nums = m.group("nums")
        if not _SPLIT.search(nums) and not _DASH.search(nums):
            continue  # singular -- the scanner already has it
        marker = text[m.start():m.start("nums")].strip()
        if not_a_california_number(text, marker, m.start("nums")):
            continue  # "section 2,235", "§ 9-318": see the scanner

        # Resolve the code: prefer a trailing "of the X Code", else walk back.
        code = None
        fwd = _TRAILING_CODE.match(text[m.end():])
        if fwd:
            entry = resolve_code(fwd.group("code"))
            code = entry.law_code if entry else None
        if code is None:
            code = _explicit_code_before(text, m.start())
        if code is None:
            code = default_code
        if code is None:
            continue  # never guess a code (precision beats recall)

        if _DASH.search(nums) and not _SPLIT.search(nums):
            first = re.match(_NUM, nums.strip())
            if first:
                out.append(ExtraCite(code, first.group(0), "range", True,
                                     m.group(0), m.start(), m.end()))
            continue

        parts = [p.strip() for p in _SPLIT.split(nums) if p.strip()]
        # The list's last member is the only one a capitalized word can follow:
        # "§§ 459, 1 Because" is § 459 and a footnote number (see the scanner).
        if len(parts) > 1 and not _DASH.search(parts[-1]) and footnote_against_number(
            text, parts[-1], m.end("nums"), list_member=True
        ):
            parts.pop()
        for part in parts:
            if _DASH.search(part):  # a range nested inside a list
                first = re.match(_NUM, part)
                if first:
                    out.append(ExtraCite(code, first.group(0), "range", True,
                                         part, m.start(), m.end()))
                continue
            if re.fullmatch(_NUM, part):
                out.append(ExtraCite(code, part, "section-list", True,
                                     m.group(0), m.start(), m.end()))
    return out


# --- Whose article is it? ----------------------------------------------------
#
# "article VI" is how city charters, bylaws, plans, and the federal
# Constitution number their parts too. In advisory opinions a bare article is
# nearly always the California Constitution; in appellate opinions it often is
# not ("By article VI of this charter", "the supremacy clause of article VI").
# So an article is kept only when the text says whose it is:
#
#   1. a constitution is named with it, in the same sentence, and it is not
#      the federal one;
#   2. the article has a letter ("XIII A", "XIII D"), a form the federal
#      Constitution never has and other documents rarely do;
#   3. it carries on a list that the California Constitution's name began:
#      "(Cal. Const., art. IV, § 17; art. XI, § 10)"; or
#   4. a few linking words join it to the California Constitution's name just
#      before: "the California Constitution provides in article II, section 10".
#
# and never when the words after it name some other document.
#
# Rules 3 and 4 reach further for the name than rule 1 does, so what may stand
# between is a closed list of words, not a distance. Prose turns to another
# source without warning: "the California Constitution has no
# case-or-controversy requirement like that of article III". The name must be
# California's own. "(Const., art. II, § 1" may be an association's, and "the
# state Constitution" another state's. The article must name a section. Both
# rules decline an article that the words after it give to something else ("art.
# XV of Rivermont's charter"), and one that the text gives as an old number
# ("formerly art. XI, § 18"), though a list runs on past an old number.

_CONST_WORD = re.compile(r"\bConst(?:\.|itutions?\b)", re.IGNORECASE)
# How far a sentence is searched for the constitution's name.
_NAME_WINDOW = 90
# A sentence end, not the period of "subd.", "art.", "sec.", "cl." or "par.".
_SENTENCE_END = re.compile(
    r"(?<!subd)(?<!subds)(?<!art)(?<!sec)(?<!secs)(?<!cl)(?<!par)(?<!Cal)(?<!Const)"
    r"[.;](?=\s|\)|\]|$)"
)
# Between a constitution's name and the article after it: "Cal. Const.,
# art. I", "the California Constitution (art. I, § 8)".
_ONLY_PUNCTUATION = re.compile(r"[\s,(\[]*")
# Before a constitution's name after the article: "... of the California
# Constitution", "art. VI, Constitution of California".
_LEADS_TO_NAME = re.compile(
    r"(?:\bof\s+(?:the\s+|our\s+|said\s+|this\s+)?[\w.\s]{0,22}|,\s*)$"
)
_DOCUMENT_NOUN = (
    r"(?:charter|by-?laws|plan|agreement|contract|lease|treaty|ordinance|compact|"
    r"convention|covenants?|declaration|policy|rules|regulations|code|act)\b"
)
# "of this charter", "of the reorganization plan". Not "of the California
# Constitution and Education Code section 92030": there the code is a second
# source, and the article is the Constitution's. Unless the name is California's,
# the code must have a section of its own, for "of the Constitution and Code of
# Ethics" and "of the Constitution and By-Laws" are an association's. "Of the
# Nevada Constitution and Government Code section 1090" is still someone else's.
_OTHER_DOCUMENT = re.compile(
    rf"""\s*,?\s*of\s+
    (?!(?-i:
        (?:the|this|said)\s+(?:
            California\s+(?:[Ss]tate\s+)?Constitution\b
          | Constitution\b (?!\s+Act\b)
            (?!\s+(?:and|or|&)\s+(?!(?:[A-Z][\w&.]*\s+(?:and\s+)?){{1,3}}Code,?\s+(?:§|[Ss]ec)))
        )
    ))
    (?:the|this|its|that|said|such|their|a|an)\s+(?:[\w'’.-]+\s+){{0,4}}?
    {_DOCUMENT_NOUN}""",
    re.VERBOSE | re.IGNORECASE,
)

# The California Constitution, by a name that can be no other's. Not the
# plural: "the federal and state Constitutions" are two.
_CALIFORNIA_NAME = (
    r"\b(?:Cal[.,]\s*Const\.|California\s+(?:[Ss]tate\s+)?Constitution\b"
    r"|Constitution\s+of\s+(?:the\s+State\s+of\s+)?California\b)"
)
_CALIFORNIA_NAME_RE = re.compile(_CALIFORNIA_NAME)

# Rule 3: what may stand between two articles of one list. It holds no period
# but an abbreviation's and no unmatched ")", so a list ends with its sentence
# or its parenthetical. A short description is passed over unless it names
# another source. "Id." is not here: `extract` never keeps an "Id." cite.
_ANOTHER_SOURCE = rf"\b(?:{_DOCUMENT_NOUN}|federal\b|United\s+States\b|U\.\s?S\.|Const)"
_LIST_MATERIAL = re.compile(
    rf"""(?:
        \(\w{{1,5}}\)                                               # "(a)"
      | ,(?![^;]*{_ANOTHER_SOURCE})\s+[a-z][a-z'’\s-]{{2,60}}(?=;)  # ", vacancies;"
      | \((?![^)]*{_ANOTHER_SOURCE})[^()\d§]{{3,250}}\)             # "(no public money)"
      | [\s,;(§\-\u2010-\u2015]
      | \d+(?:\.\d+)*\b                                           # "17-19, 28"
      | subds?\.
      | (?:and|or|see|also|now|then|former(?:ly)?|sections?|subdivisions?)\b
      | art\s+[IVXL]+\b                                           # "art IV" for "art. IV"
    )*+""",
    re.VERBOSE | re.IGNORECASE,
)
_LIST_REACH = 320

# Rule 4: the name, and the words that lead from it to its own article. Not "is
# found in", whose subject may be someone else's: "the requirement missing from
# the California Constitution is found in article III, section 2". Not "added to
# the California Constitution as" or "was found in", which say where a provision
# once stood.
_LINKED_NAME = re.compile(
    rf"""{_CALIFORNIA_NAME} (?:
        \s+(?:provides|states|declares),?\s+in
      | \s+at
      | [\s,(]+(?:specifically|e\.g\.|(?:see\s+)?now),?
    )\s+$""",
    re.VERBOSE,
)
_LINK_REACH = 80

# What makes rules 3 and 4 decline. First, no section: "Cal. Const., art. VI,
# § 10, and article III" turns to the federal courts.
_NAMES_A_SECTION = re.compile(r"[\s,]*(?:§|[Ss]ec(?:tion)?s?\b)")
# The rest of an article's own cite: "-1510", ", 25", ", subds. (a)-(c)".
_REST_OF_CITE = r"""\w*(?:
        \(\w{1,5}\) | [\s,§(\[\-\u2010-\u2015] | \d+(?:\.\d+)*[a-z]?\b
      | (?:and|or|to|through|&)\s+(?=[(\d§]) | et\s+seq\b\.?
      | (?:subdivision|paragraph)s?\b | (?:subd|par)s?\.
    )*+"""
# Second, what comes next gives it to something else: "of the Rivermont City
# Charter"; ", Rivermont City Charter"; "[city charter]"; ", ch. 8, Mun. Code";
# "cl. 1", the federal Constitution's form; or, in the rest of the clause but not
# past an "and", the federal side: "(U.S.)", ", which limits the federal courts".
_CLAIMED_AFTER = re.compile(
    rf"""{_REST_OF_CITE}(?:
        of\b | (?:chapter|ch|division|div|title|tit|part|clause|cl)\b
      | (?:(?!\b(?:and|or|than)\b)[^.;)&]){{0,80}}?\b(?:federal\b|United\s+States\b|U\.\s?S\.)
      | (?-i:(?:[A-Z][\w.'’-]*\s+(?:and\s+|of\s+)?){{0,6}}(?=[A-Z]))(?:{_DOCUMENT_NOUN}|Const)
      | (?<=[(\[])[^()\[\]]{{0,60}}?{_DOCUMENT_NOUN}[)\]]
    )""",
    re.VERBOSE | re.IGNORECASE,
)
# Third, it is an old number: "formerly art. XI, § 18", "then art. XIII, § 21";
# "art. XIII, § 42, now art. XVI, § 17". "Former Cal. Const., art. XI, § 6" makes
# the whole list old, until a "now".
_CALLED_FORMER = re.compile(
    rf"""\b(?i:(?:former(?:ly)?|then|prior|old|original)[\s,(]*|1[89]\d\d\s+)
    (?:{_CALIFORNIA_NAME}[\s,(\[]*)?$""",
    re.VERBOSE,
)
_CALLED_NOW = re.compile(r"\bnow[\s,(]*$", re.IGNORECASE)
_NUMBERED_ANEW = re.compile(
    rf"""{_REST_OF_CITE}
    (?: (?:now|currently|later|before|until|then\s+in|as\s+it\s+(?:then\s+)?(?:read|stood))\b
      | (?:(?:since|which|as|and|amended)\s+)*
        (?:repealed|superseded|renumbered(?!\s+from)|became\s+(?:art|sec|§))
    )""",
    re.VERBOSE | re.IGNORECASE,
)
# A list member with a singular verb right after it is not in the list but opens
# a clause of its own: "and article III, section 2 limits the federal courts".
_HAS_A_VERB = re.compile(
    rf"""{_REST_OF_CITE}(?<=\s)(?<![,(\[]\s)
    (?-i:is|may|might|must|can(?:not)?|could|should|would|shall|will|[a-z]{{2,}}(?:s|ed))\b""",
    re.VERBOSE | re.IGNORECASE,
)


# Rule 5, only when the caller asks for it (`document_names_it`). An opinion on
# California law names the Constitution once and then writes "article XI,
# section 5". The name is elsewhere in the document, so this is an inference
# and carries a form of its own. It is declined when anything nearby could own
# the article instead: another constitution, a charter, or bylaws.
CONSTITUTION_INFERRED = "constitution-inferred"
_OTHER_OWNER_NEARBY = re.compile(
    r"""\b(?i:charters?|by-?laws|declaration\s+of\s+trust|articles\s+of\s+incorporation)\b
      | \b(?i:joint\s+(?:exercise\s+of\s+)?powers\s+agreements?|JPAs?|MO[UA]s?
          |memorand(?:um|a)\s+of\s+(?:understanding|agreement))\b
      | \b(?i:federal|United\s+States|U\.\s?S\.)\s+Const
      | \bConst(?:\.|itution)\s+of\s+(?i:the\s+)?United\s+States\b
      | \b(?!California\b|State\b|The\b|Our\b|This\b|Said\b|Present\b|Former\b|Under\b|See\b)
        [A-Z][a-z]+\s+(?:State\s+)?Constitution\b""",
    re.VERBOSE,
)
_NEARBY = 200
# "under the state (art. I, § 9) and federal (art. I, § 10) constitutions".
_FEDERAL_LABEL = re.compile(r"\b(?:federal|U\.\s?S\.)\s*\(\s*$")
# Documents with articles of their own. Built on `_DOCUMENT_NOUN`, the list the
# rules use for a document named AFTER an article, so a document is known on
# both sides or neither. The two were separate lists once, and "the Joint Powers
# Agreement, article IV, section 3" got through on the side that lacked it.
_JOINT_POWERS = (
    r"(?:joint\s+(?:exercise\s+of\s+)?powers\s+(?:agreements?|authority\s+agreements?)|JPAs?"
    r"|MO[UA]s?|memorand(?:um|a)\s+of\s+(?:understanding|agreement))\b"
)
_ANY_DOCUMENT = rf"\b(?:{_JOINT_POWERS}|(?:deed|indenture|lease|trust)\b|{_DOCUMENT_NOUN})"
_DOCUMENT_BEFORE = re.compile(
    rf"{_ANY_DOCUMENT}[,:]?(?:\s+supra,?)?(?:\s+(?:at|in|under))?\s*\(?\s*$", re.IGNORECASE
)
# "Ohio has a constitutional provision (art. XVIII, § 3)".
_OTHER_STATE = re.compile(
    r"\b(?:Alabama|Alaska|Arizona|Arkansas|Colorado|Connecticut|Delaware|Florida|Georgia"
    r"|Hawaii|Idaho|Illinois|Indiana|Iowa|Kansas|Kentucky|Louisiana|Maine|Maryland"
    r"|Massachusetts|Michigan|Minnesota|Mississippi|Missouri|Montana|Nebraska|Nevada"
    r"|New\s+(?:Hampshire|Jersey|Mexico|York)|(?:North|South)\s+(?:Carolina|Dakota)|Ohio"
    r"|Oklahoma|Oregon|Pennsylvania|Rhode\s+Island|Tennessee|Texas|Utah|Vermont|Virginia"
    r"|Washington|Wisconsin|Wyoming)\b"
)
# An old number, in words other than "former" and "then": "originally, it was in
# article IV, section 31", "the predecessor provision, art. XI, § 5".
_OLD_NUMBER_NEARBY = re.compile(
    r"\b(?:original(?:ly)?|initially|predecessor|replac(?:ed|ing)|supersed(?:ed|ing)"
    r"|renumbered|redesignated|between\s+1[89]\d\d\s+and|(?:in|of)\s+18\d\d\s+as|as\s+adopted"
    r"|(?:Const\.|Constitution)\s+of\s+1[89]\d\d|1[89]\d\d\s+Constitution)\b",
    re.IGNORECASE,
)
_OLD_NUMBER_REACH = 100
# "section 18.15 Accordingly": section 18 and footnote 15.
_DECIMAL_THEN_SENTENCE = re.compile(r"\s+[A-Z][a-z]")
# A document that cites its own subject's articles this way ("Bylaws, art. III",
# "the Agreement, article II", "article II of the lease") may cite them bare as
# well, at any distance. Not a code: "Government Code article" is a heading.
_NUMBERS_ANOTHER_DOCUMENT = re.compile(
    rf"""\b(?i:charter|by-?laws),?\s+(?:supra,?\s+)?(?:in\s+)?(?:arts?\.|article\s)
      | (?!(?i:code|act|rules|regulations)\b)(?i:{_ANY_DOCUMENT}),?\s+
        (?:supra,?\s+)?(?:in\s+)?(?i:arts?\.|articles?)\s+[IVXL]+\b
      | \b(?i:arts?\.|articles?)\s+[IVXL]+(?:,?\s+(?i:section|sec\.|§)\s*[\d.]+)?
        \s+of\s+(?i:the|this|that|said)\s+(?:[\w'’.-]+\s+){{0,3}}?
        (?i:{_JOINT_POWERS}|(?:agreement|contract|lease|deed|indenture|compact|charter|by-?laws)\b)""",
    re.VERBOSE,
)
_ROMAN_VALUE = {"I": 1, "V": 5, "X": 10, "L": 50}
_LAST_ARTICLE = 35


def _is_a_california_article(article: str) -> bool:
    """A numeral the California Constitution could have: "XL" is a misread "XI"."""
    values = [_ROMAN_VALUE[ch] for ch in article]
    total = sum(-v if v < after else v for v, after in zip(values, [*values[1:], 0], strict=True))
    return total <= _LAST_ARTICLE


# "section 5 of article XI": the section comes first.
_SECTION_OF = re.compile(
    r"(?:\b[Ss]ection|\b[Ss]ec\.|§)\s*(?P<section>\d+(?:\.\d+)*)"
    r"(?:\s*,?\s*(?:subdivision|subd\.)?\s*(?:\(\w{1,3}\))+)?\s*,?\s+of\s+$"
)


def _another_owner_nearby(text: str, start: int, end: int) -> bool:
    return _OTHER_OWNER_NEARBY.search(
        text, max(0, start - _NEARBY), min(len(text), end + _NEARBY)
    ) is not None


def names_a_california_article(text: str) -> bool:
    """Does the text cite some article of the California Constitution by name?

    (A caller with several text fields should ask about all of them.)"""
    return any(
        _constitution_named(text, m.start(), m.end()) == "california"
        for m in _CONST.finditer(text)
    )


def numbers_another_documents_articles(text: str) -> bool:
    """Does the text cite some other document's own articles by number: a
    charter's, bylaws', an agreement's?"""
    return _NUMBERS_ANOTHER_DOCUMENT.search(text) is not None


def _whose(text: str, name: re.Match[str]) -> str:
    """Whose "Constitution" is `name`? 'federal', 'california', or 'unsaid':
    "the Constitution" alone, or a name this module does not know."""
    if is_federal_constitution(text, name.start(), name.end()):
        return "federal"
    near = _CALIFORNIA_NAME_RE.finditer(text, max(0, name.start() - 30), name.end() + 30)
    return "california" if any(n.start() <= name.start() < n.end() for n in near) else "unsaid"


def _constitution_named(text: str, start: int, end: int) -> str | None:
    """Whose constitution is named in the same sentence as the article at
    text[start:end], nearest first (see `_whose`), or None if none is."""
    # Directly before: "Cal. Const., art. I", "Constitution (art. I, § 8)".
    lo = max(0, start - 40)
    before = [m for m in _CONST_WORD.finditer(text, lo, start)
              if _ONLY_PUNCTUATION.fullmatch(text, m.end(), start)]
    if before:
        return _whose(text, before[-1])
    # After, in the same sentence: "article XIII D, section 6, of the
    # California Constitution".
    stop = _SENTENCE_END.search(text, end, end + _NAME_WINDOW)
    hi = stop.start() if stop else min(len(text), end + _NAME_WINDOW)
    for m in _CONST_WORD.finditer(text, end, hi):
        if _LEADS_TO_NAME.search(text, end, m.start()):
            return _whose(text, m)
    return None


def _carries_on_the_list(text: str, list_from: int | None, start: int, end: int) -> bool:
    """Rule 3: is there only list material from `list_from` to the article at
    text[start:end]?

    Not if the article may open a clause of its own, as a spelled-out "article"
    does after a comma or a semicolon: "In contrast to Cal. Const., art. VI,
    § 10, article III, section 2, by its terms, confines".
    """
    return (
        list_from is not None
        and start - list_from <= _LIST_REACH
        and _LIST_MATERIAL.fullmatch(text, list_from, start) is not None
        and not (
            text.startswith(("article", "Article"), start)
            and text[list_from:start].rstrip().endswith((",", ";"))
        )
        and _HAS_A_VERB.match(text, end) is None
    )


def _called_former(text: str, at: int) -> bool:
    """Is the article or name that starts at `at` called an old one?"""
    return _CALLED_FORMER.search(text, max(0, at - 70), at) is not None


def _inferred_article(
    text: str, m: re.Match[str], article: str, section: str | None, end: int
) -> ExtraCite | None:
    """Rule 5: the bare article at `m`, if it names a section and nothing nearby
    could own it."""
    start = m.start()
    if section is None:
        before = _SECTION_OF.search(text, max(0, start - 60), start)
        if before is None:
            return None
        section, start = before["section"], before.start()
    if (
        not _is_a_california_article(article)
        or ("." in section and _DECIMAL_THEN_SENTENCE.match(text, end))
        or _CLAIMED_AFTER.match(text, end)
        or _FEDERAL_LABEL.search(text, max(0, start - 20), start)
        or _DOCUMENT_BEFORE.search(text, max(0, start - 60), start)
        or _OTHER_STATE.search(text, max(0, start - _NEARBY), start)
        or _OLD_NUMBER_NEARBY.search(
            text, max(0, start - _OLD_NUMBER_REACH), end + _OLD_NUMBER_REACH
        )
        or _called_former(text, start)
        or _called_former(text, m.start())
        or _NUMBERED_ANEW.match(text, end)
        or _another_owner_nearby(text, start, end)
    ):
        return None
    return ExtraCite(
        code="CONS", section=f"{article}-{section}", form=CONSTITUTION_INFERRED,
        verifiable=True, raw=text[start:end].strip(), start=start, end=end,
    )


def find_constitution(text: str, *, document_names_it: bool = False) -> list[ExtraCite]:
    """California Constitution articles, with a section where one is given.

    `document_names_it` turns on rule 5: the caller has found an article of the
    California Constitution cited by name in this document
    (`names_a_california_article`), so a bare "article XI, section 5" is kept
    too, under the form `CONSTITUTION_INFERRED`, unless something nearby could
    own it.

    Stored under code **'CONS'**, matching the scanner's `law_code` for the
    California Constitution. An earlier draft used 'CONST' and produced two
    codes for one authority in the same table -- which quietly breaks the whole
    point of the citations table, since "every opinion citing article XIII A"
    would then have to know both spellings. Section is 'XIII A' or 'XIII A-1'.
    Prop 13 (art. XIII A) and Prop 218 (art. XIII D) are core practice here.
    """
    out: list[ExtraCite] = []
    list_from: int | None = None  # how far a list that California's name began has got
    list_is_old = False  # "Former Cal. Const." began it, and no "now" since
    for m in _CONST.finditer(text):
        art = re.sub(r"\s+", " ", m.group("article").upper()).strip()
        # "XIIIA" written without a space is the same article as "XIII A".
        art = re.sub(r"^([IVXL]+)([A-D])$", r"\1 \2", art)
        section = m.group("section")
        end = m.end()
        if section and (
            _FRACTION_AFTER_RE.match(text, end)
            or text[end:end + 1].isalpha()
            or footnote_against_number(text, section, end, list_member=False)
        ):
            # "art. VI, § 4½" is not section 4, "§ 1a" is not section 1 (nor is
            # OCR's "2y2" section 2), and "section 17.6 A dominant theme" is not
            # section 17.6: keep the article, not the section.
            section, end = None, m.end("article")
        named = _constitution_named(text, m.start(), end)
        if named == "federal" or _OTHER_DOCUMENT.match(text, end):
            continue
        if named is None and " " not in art:
            # A bare "article VI": California's only if a linking phrase or a
            # list carries the name to it.
            link = _LINKED_NAME.search(text, max(0, m.start() - _LINK_REACH), m.start())
            if link:
                list_is_old = _called_former(text, link.start())
            elif not _carries_on_the_list(text, list_from, m.start(), m.end()):
                if document_names_it and (
                    inferred := _inferred_article(text, m, art, section, end)
                ):
                    out.append(inferred)
                continue
            if (
                not _NAMES_A_SECTION.match(text, m.end("article"))
                or _CLAIMED_AFTER.match(text, m.end())
            ):
                continue
            if _CALLED_NOW.search(text, max(0, m.start() - 20), m.start()):
                list_is_old = False
            if (
                list_is_old
                or _called_former(text, m.start())
                or _NUMBERED_ANEW.match(text, m.end())
            ):
                # Not kept; the list goes on from it, or from its closing ")".
                list_from = m.end() + text.startswith(")", m.end())
                continue
            named = "california"
        elif named == "california":
            list_is_old = _called_former(text, m.start())
        if named == "california":
            list_from = m.end()
        out.append(
            ExtraCite(
                code="CONS",
                section=f"{art}-{section}" if section else art,
                form="constitution", verifiable=True, raw=m.group(0).strip(),
                start=m.start(), end=m.end(),
            )
        )
    return out


_ABBREV_RE = re.compile(r"^[A-Z][A-Z&.\s]{1,12}$")   # "CCP", "B&P", "P.U.C."


def named_code_is_explicit(code_text: str) -> bool:
    """Is this run of prose an explicit code name, not an English word?

    The code resolver accepts the bare words "family", "elections",
    "water", "education", "penal" and "civil" as code names, so the scanner's
    backward walk turns "...his immediate family. Section 82029..." into a
    Family Code citation and "...statewide special elections. (section
    85305)..." into an Elections Code one. Measured on the FPPC letters
    2026-09-06: 303 "Family Code" cites, essentially all of them this.

    An explicit code name either contains the word "Code" ("Family Code",
    "Civ.Code", "Gov't Code") or is an all-caps abbreviation ("CCP", "PUC").
    A single lowercase or capitalized English word is neither, and its
    section is left to the corpus default (which, for the FPPC, is the
    Political Reform Act -- where 82029 and 85305 actually live).
    Reported upstream as a resolver bug; this is the local guard.
    """
    t = code_text.strip().rstrip(".,;:")
    if re.search(r"\bcode\b", t, re.IGNORECASE):
        return True
    return bool(_ABBREV_RE.match(t))


def _explicit_code_before(text: str, end: int) -> str | None:
    """law_code of an explicit code name ending at `end`, else None.

    The scanner's backward walk finds the longest run of words before `end`
    that resolves to a code; `named_code_is_explicit` then refuses plain
    English words the resolver happens to know ("family", "elections").
    """
    back = _walk_backward_for_code(text, end)
    if back is None:
        return None
    entry, start = back
    if not named_code_is_explicit(text[start:end]):
        return None
    return entry.law_code


def _resolve(name: str | None, default_code: str | None) -> str | None:
    """Map a captured code name to its abbreviation, else fall back."""
    if name:
        entry = resolve_code(name)
        return entry.law_code if entry else None
    return default_code
