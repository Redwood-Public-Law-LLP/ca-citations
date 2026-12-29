"""One entry point that runs every citation form over a document's text.

Precision beats recall here, by design: a citation must never be invented,
and a citation index is meant to answer "every opinion citing Gov. Code
§ 1091.5" exactly. So each extractor either resolves a
code confidently or declines — nothing is guessed from context.

What the `verifiable` flag means, and why it is stored per-row: a California
statute cite can be checked against the official code text, and a CCR cite
against the official CCR. CCR titles 6 (empty) and 24 (Building Standards,
published separately) cannot be checked that way. Storing the flag
means the MCP server can say which cites in a document it can stand behind.

Three MECHANICAL signals ride along with each citation — `depth`, `quote` and
`parenthetical`. All three are countable or verbatim; none of them says whether
the document approves of the authority or reasons against it. Free Law
Project shipped `depth`, left `treatment` commented out in their own model,
and built parenthetical extraction instead so
the reader sees the citing document's own words. That is the order followed
here, and a treatment label is deliberately absent.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from ca_citations import context, extra
from ca_citations.models import SpannedCitation
from ca_citations.scanner import scan

# The section anchor, for splitting a strict-scan span into code-name head and rest.
_SECTION_MARKER_RE = re.compile(
    r"\s*(?:§{1,2}|\bsections?\b|\bsecs?\.)", re.IGNORECASE
)


# --- guards on the one inferred kind (`include_declared`) ---------------------
#
# The scanner hands every bare anchor in a document with a default-code note to
# that code. For a draft checker that is right: it shows its guess and a person
# reads it. For an index it is not, because a bare "section 23153" right after
# "Vehicle Code section 23152" is the Vehicle Code's, and "section 1983 of
# title 42" is no California section at all. A declared cite is therefore kept
# only when nothing nearby could own it instead. Each guard declines; none
# re-attributes.

# How far back "nearby" reaches: roughly the sentence and the one before it.
_DECLARED_WINDOW = 200

# An anchor that is followed by a number, i.e. one that cites something.
_CITING_ANCHOR_RE = re.compile(r"(?:§{1,2}|\bsections?\b|\bsecs?\.)\s*\d", re.IGNORECASE)

# "section 3 of the Act", "Section 1983 of title 42", "section 2 of Proposition
# 47": the words say what the section belongs to, and the scanner did not
# resolve them to a California code (it would have been a named cite if so).
_DECLARED_OF_RE = re.compile(r"\s*(?:\([^)]{1,12}\)\s*)*,?\s*of\b", re.IGNORECASE)

# Sources that are not a California code, named shortly before the anchor.
_FOREIGN_SOURCE_RE = re.compile(
    r"U\.\s?S\.\s?C\b|United\s+States\s+Code|C\.\s?F\.\s?R\b|Code\s+Regs\b"
    r"|Restatement|Witkin|Revised\s+Statutes|\bStats?\.|\bRules?\s+of\s+Court"
    r"|(?:Municipal|Administrative|County|City|Zoning|Internal\s+Revenue|Model|Uniform)"
    r"\b[\w\s'’]{0,30}?\bCode|Penal\s+Law"
    r"|\bConst\b|Constitution|\barticle\s+[IVXLC]+\b|\bart\.\s*[IVXLC]+\b"
    r"|\bProposition\s+\d|\btit(?:le|\.)\s*\d|\bordinance\b|\bcharter\b",
    re.IGNORECASE,
)

# "a section 1983 action", "an section ..." -- the section is a label for a
# kind of claim or motion. "commencing with Section 830" cites a chapter.
_DECLARED_LEAD_IN_RE = re.compile(r"(?:\b(?:a|an)|commencing\s+with)\s+$", re.IGNORECASE)

# --- what sits right against the anchor ---
#
# An abbreviation for another body of law ("ORS § 475.323", "LAMC, § 41.18",
# "LAMC section 3.28.100"), or the close of a title's parenthetical ("Practice
# Manual (July 2007 rev.) §§ 8.2, 8.3"). A roman numeral is a heading number.
_ABUTS_ABBREV_RE = re.compile(r"(?:\b([A-Z]{2,})\.?,?|\))\s*$")
_ROMAN_RE = re.compile(r"[IVXLC]+")

# A capitalized title ("N.Y. Penal Law § 70.02", "Guidelines section 15091"),
# unless that word opens the sentence ("Under section 654") or is a possessive
# ("Smith's section 995 motion").
_ABUTS_TITLE_RE = re.compile(r"(?P<lead>.*?)\b[A-Z][A-Za-z&.]*\s+$", re.DOTALL)

# A private instrument or a local code: "The lease, at section 12", "the
# policy's section 5", "the city's zoning code section 17.24".
_ABUTS_INSTRUMENT_RE = re.compile(
    r"\b(?:agreement|lease|contract|policy|bylaws?|cc&r['’]?s?|plan|manual|handbook"
    r"|ordinance|charter|guidelines?|code)(?:['’]s)?\s*,?\s+"
    r"(?:(?:provides|states|says)\s+)?(?:(?:at|in)\s+)?$",
    re.IGNORECASE,
)

# A capitalized "Section" in the middle of a sentence is how statutes and
# regulations cite themselves, so it marks quoted text of some law: "A finding
# under Section 15091 shall be made" is a regulation speaking, and the number
# is its own. An opinion's own prose capitalizes the word to open a sentence,
# a parenthetical or a heading.
_SECTION_WORD_RE = re.compile(r"Sections?\b")
_SENTENCE_OPEN_RE = re.compile(
    r"(?:^|[.!?:;]|[.!?][\"”’)\]]|\(|\[|\n|[—–])\s*$"
    r"|\((?:See(?:\s+also)?|Cf\.|Accord|E\.g\.,)\s+$"          # "(See Section 654;"
    r"|(?:^|[.!?][\"”’)\]]?\s+)[A-Z][a-z]+,\s+$"    # "Thus, Section 654"
    r"|\b(?:Under|Of|In|By|To|With|And|From)\s+$"              # a title-case heading
)

# A list of sections that says only at its end what it belongs to: "Section
# 262, Section 264.1, subdivision (a) or (b) of Section 288, or subdivision (a)
# of Section 289 of the Penal Code"; "sections 1981 and 1983 of title 42";
# "sections 300 and 361 under the Welfare and Institutions Code". Each list
# item is one token that cannot be split, so a long run cannot be re-read in
# many ways. "of this code" is the declared code speaking of itself.
_DECLARED_LIST_TAIL_RE = re.compile(
    r"(?i:[\s,;]|\(\w{1,4}\)|\d+(?:\.\d+)*[a-z]?\b|§"
    r"|\b(?:sections?|subdivisions?|paragraphs?|or|and|to|through|inclusive|both)\b"
    r"|\bsubds?\.|\bpars?\.|\bof\s+(?=sections?\b|§))*"
    r"(?:(?i:of)\b(?!\s+this\s+code\b)"
    r"|(?:in|under)\s+the\s+[A-Z][A-Za-z&,\s]{2,45}?\bCode\b)"
)
_LIST_TAIL_REACH = 300
_OF_THIS_CODE_RE = re.compile(r"[\s\S]{0,20}?\bof\s+this\s+code\b", re.IGNORECASE)

# "section 5 of the federal Voting Rights Act, not section 2": a bare cite
# joined to one that is tied to something else belongs with it.
_JOINED_RE = re.compile(r"\b(?:not|and|or|nor|than)\s+$", re.IGNORECASE)

# A default-code note that the document quotes from somewhere else.
_QUOTED_NOTE_RE = re.compile(
    r"[\"\u201c][^\"\u201d]{0,80}?(?:statutory|section|code)\s+(?:references|citations)"
    r"\s+(?:in\s+this\s+opinion\s+)?(?:are|will\s+be|refer)\s+to\b",
    re.IGNORECASE,
)


def _anchor_start(text: str, c: SpannedCitation) -> int:
    """Where the "section"/"§" that introduces this cite begins. In a list
    ("§§ 8.2, 8.3") the later items share the first one's anchor."""
    last = None
    for a in _CITING_ANCHOR_RE.finditer(text, max(0, c.span_start - 120), c.span_end):
        if a.start() <= c.span_start:
            last = a.start()
    return c.span_start if last is None else last


def _tied_elsewhere(text: str, c: SpannedCitation) -> bool:
    """Whether the words after a bare cite say it belongs to something the
    scanner did not resolve: "of the Plan", "of title 42". Not "of this code"."""
    return bool(_DECLARED_OF_RE.match(text, c.span_end)) and not _OF_THIS_CODE_RE.match(
        text, c.span_end)


def _owned_elsewhere(text: str, cites: list[SpannedCitation]) -> set[str]:
    """Section numbers the document ties, anywhere, to something the scanner
    did not resolve: "section 12.10 of the Plan", "Section 5 of the Voting
    Rights Act". A later bare "section 12.10" is that thing's too."""
    return {
        c.section_num for c in cites
        if c.attribution == "document_default" and _tied_elsewhere(text, c)
    }


def _abuts_another_source(text: str, anchor: int) -> bool:
    """Whether what sits right against the anchor names something else."""
    before = text[max(0, anchor - 60):anchor]
    if _SECTION_WORD_RE.match(text, anchor):
        # Capitalized: fine only where an opinion's own prose would capitalize.
        return not _SENTENCE_OPEN_RE.search(before)
    m = _ABUTS_ABBREV_RE.search(before)
    if m and not (m.group(1) and _ROMAN_RE.fullmatch(m.group(1))):
        return True
    if _ABUTS_INSTRUMENT_RE.search(before):
        return True
    t = _ABUTS_TITLE_RE.fullmatch(before)
    if t and not before.rstrip().endswith(("'s", "’s")):
        lead = t.group("lead")
        if lead.strip() and not re.search(r"(?:[.!?:;][\"”’)\]]?|[(\[\"“\n])\s*$",
                                          lead):
            return True
    return False


def _declared_is_safe(text: str, c: SpannedCitation, cites: list[SpannedCitation],
                      named_elsewhere: set[tuple[str, str]],
                      owned_elsewhere: set[str]) -> bool:
    """Whether a document-default cite may be kept in an index. See the guards
    above; any one of them declines."""
    start, end = c.reference_start, c.span_end
    if _DECLARED_OF_RE.match(text, end):
        return False
    if _DECLARED_LIST_TAIL_RE.match(text[end:end + _LIST_TAIL_REACH]):
        return False
    if c.section_num in owned_elsewhere:
        return False  # the document says "section N of the <something else>"
    anchor = _anchor_start(text, c)
    if _abuts_another_source(text, anchor):
        return False
    if any(code != c.law_code and sec == c.section_num for code, sec in named_elsewhere):
        return False  # the document names this very number under another code
    lo = max(0, start - _DECLARED_WINDOW)
    window = text[lo:start]
    if _DECLARED_LEAD_IN_RE.search(window) or _FOREIGN_SOURCE_RE.search(window):
        return False
    nearby = [o for o in cites if o.span_end > lo and o.span_start < start]
    if any(o.law_code != c.law_code for o in nearby):
        return False  # another code was cited just before: the bare cite may be its
    if _JOINED_RE.search(text[lo:anchor]) and any(
        o.attribution == "document_default" and _tied_elsewhere(text, o)
        and not re.search(r"[.!?]\s+[A-Z(]", text[o.span_end:anchor])
        for o in nearby
    ):
        return False
    # An anchor just before that the scanner resolved to nothing (another
    # state's code, a local code) may own this one too.
    for a in _CITING_ANCHOR_RE.finditer(text, lo, start):
        if not any(o.span_start <= a.start() < o.span_end for o in cites):
            return False
    return True


@dataclass(frozen=True)
class _Occurrence:
    """One appearance of one citation in one text field."""

    code: str
    section: str
    form: str
    verifiable: bool
    raw: str
    start: int
    end: int
    field_no: int  # which text field this came from; spans only compare within one
    text: str      # that field, for looking at what follows the citation


@dataclass(frozen=True)
class ExtractedCite:
    code: str
    section: str
    form: str          # 'section' | 'ccr' | 'range' | 'commencing' | '*-bare' | '*-declared'
    verifiable: bool
    raw: str
    depth: int = 1
    quote: str | None = None
    parenthetical: str | None = None
    # How many of `depth` took their code from the document's own "further
    # statutory references are to the X Code" note. Always 0 unless the caller
    # asked for `include_declared`.
    declared_depth: int = 0
    # How many of `depth` are a bare "article XI, section 5" given to the
    # California Constitution because the document names it elsewhere. Always 0
    # unless the caller asked for `include_bare_articles`. When it equals
    # `depth`, the form is 'constitution-inferred'.
    inferred_depth: int = 0

    @property
    def declared_only(self) -> bool:
        """True when no occurrence names the code: every one is inferred from
        the document's note. The form then ends in '-declared'."""
        return self.declared_depth == self.depth

    @property
    def quoted(self) -> bool:
        """True when statutory text was quoted at one of the occurrences."""
        return self.quote is not None


def _occurrences(
    text: str,
    field_no: int,
    default_code: str | None = None,
    default_range: tuple[int, int] | None = None,
    include_declared: bool = False,
    include_bare_articles: bool = False,
) -> list[_Occurrence]:
    """Every citation occurrence in one text field, in no particular order.

    `default_code` / `default_range`: see `extract`. A section reference with
    no explicit code name is attributed to the default only if its number is
    inside the range; such occurrences carry a '-bare' form suffix.

    `include_declared`: see `extract`. A section whose code comes from the
    document's own note carries a '-declared' form suffix.

    `include_bare_articles`: `extract` has already decided that the document as
    a whole allows it (see there).
    """
    out: list[_Occurrence] = []

    def add(code: str, section: str, form: str, verifiable: bool,
            raw: str, start: int, end: int) -> None:
        out.append(
            _Occurrence(code, section, form, verifiable, raw, start, end, field_no, text)
        )

    def code_name_is_explicit(raw: str) -> bool:
        # A code named BEFORE the section marker must be an explicit code name,
        # not an English word the resolver happens to know ("family. Section
        # 82029"). See extra.named_code_is_explicit. Forward forms ("Section
        # 241 of the Public Utilities Code") always carry the word "Code".
        head = _SECTION_MARKER_RE.split(raw, maxsplit=1)[0]
        return not head.strip() or extra.named_code_is_explicit(head)

    def named_explicitly(c: SpannedCitation, first_raw: dict[int, str]) -> bool:
        # Judged on the FIRST citation of the reference: in "Penal Code
        # sections 187 and 82044" the second citation's raw is just "82044",
        # and the code name lives in the first one's. For the Constitution,
        # "named" already means "Const." / "Constitution" was written with the
        # article; the code-name test does not apply to it.
        if c.attribution != "named":
            return False
        if c.law_code == "CONS":
            return True
        return code_name_is_explicit(first_raw.get(c.reference_start, c.raw))

    def first_raws(cites: list[SpannedCitation]) -> dict[int, str]:
        return {c.span_start: c.raw for c in cites if c.span_start == c.reference_start}

    # 1. Plain statutory sections, via the scanner.
    kept_spans: set[tuple[int, int]] = set()
    # "Former Government Code section 6254" cites a number whose current text
    # is not what the document construed, so it is not an occurrence of the
    # current section. Its span is remembered so the pattern extractors below
    # cannot re-add the same words under the current section.
    former_spans: list[tuple[int, int]] = []
    strict = scan(text)
    strict_first = first_raws(strict)
    declared_ok = include_declared and not _QUOTED_NOTE_RE.search(text)
    named_elsewhere = {
        (c.law_code, c.section_num) for c in strict if c.attribution == "named"
    } if declared_ok else set()
    owned_elsewhere = _owned_elsewhere(text, strict) if declared_ok else set()
    for c in strict:
        if c.former:
            former_spans.append((c.span_start, c.span_end))
            continue
        # The scanner also infers codes from context (Id., the document's
        # default note, carry-forward). This index stores only what the text
        # names; the corpus default is handled, range-guarded, in 1b. The one
        # inferred kind a caller may ask for is the document's own note, kept
        # apart by its form. "Id." and carry-forward are never kept. (An
        # article that a list or a linking phrase ties to the California
        # Constitution's name is, by `extra.find_constitution`'s own rules.)
        if c.attribution == "document_default":
            if (
                declared_ok and c.law_code != "CONS"
                and _declared_is_safe(text, c, strict, named_elsewhere, owned_elsewhere)
            ):
                kept_spans.add((c.span_start, c.span_end))
                form = "range-declared" if c.range_end else "section-declared"
                add(c.law_code, c.section_num, form, True, c.raw, c.span_start, c.span_end)
            continue
        if not named_explicitly(c, strict_first):
            continue
        # A Constitution section is meaningless without its article: every
        # article restarts its own numbering.
        if c.law_code == "CONS" and not c.article:
            continue
        kept_spans.add((c.span_start, c.span_end))
        if c.law_code == "CONS":
            # find_constitution's key ('XIII D-6'), so one authority never has
            # two identities in the table.
            add("CONS", f"{c.article}-{c.section_num}", "constitution", True, c.raw,
                c.span_start, c.span_end)
            continue
        form = "range" if c.range_end else "section"
        add(c.law_code, c.section_num, form, True, c.raw, c.span_start, c.span_end)

    # 1b. Bare sections attributed to the corpus default, range-guarded.
    # Anything the default run finds that the strict pass did not keep is, by
    # construction, an anchor with no explicit code name near it -- including
    # one whose only "code name" was a plain English word refused above.
    if default_code is not None and default_range is not None:
        defaulted = scan(text, default_law_code=default_code)
        defaulted_first = first_raws(defaulted)
        for c in defaulted:
            if c.former:
                former_spans.append((c.span_start, c.span_end))
                continue
            if (c.span_start, c.span_end) in kept_spans:
                continue
            if c.law_code != default_code and (
                c.attribution == "id" or named_explicitly(c, defaulted_first)
            ):
                # A real, explicit other code (the strict pass owns it), or an
                # "Id." pointing at one: neither is a bare cite to the default.
                continue
            if not _section_in_range(c.section_num, default_range):
                continue
            add(default_code, c.section_num, "section-bare", True, c.raw,
                c.span_start, c.span_end)

    # 2. Plural lists, dash ranges, chapter references, the Constitution.
    #    3. California Code of Regulations.
    named = (
        *extra.find_section_lists(text),
        *extra.find_ranges(text),
        *extra.find_commencing(text),
        *extra.find_constitution(text, document_names_it=include_bare_articles),
        *extra.find_ccr(text),
    )
    for e in named:
        add(e.code, e.section, e.form, e.verifiable, e.raw, e.start, e.end)

    # 2b. The same list/range forms, bare, under the corpus default.
    if default_code is not None and default_range is not None:
        named_keys = {(e.code, e.section, e.start) for e in named}
        for e in (
            *extra.find_section_lists(text, default_code=default_code),
            *extra.find_ranges(text, default_code=default_code),
        ):
            if (e.code, e.section, e.start) in named_keys:
                continue
            if e.code != default_code or not _section_in_range(e.section, default_range):
                continue
            add(e.code, e.section, e.form + "-bare", e.verifiable, e.raw, e.start, e.end)

    # "section 6 of article XIII D of the California Constitution": the scanner
    # stores CONS 'XIII D-6' and find_constitution sees only "article XIII D".
    # The article-only match is the same words, less precisely, so it goes.
    sectioned = [o for o in out if o.code == "CONS" and "-" in o.section]
    out = [
        o for o in out
        if not (
            o.code == "CONS" and "-" not in o.section
            and any(
                s.section.startswith(o.section + "-") and o.start < s.end and s.start < o.end
                for s in sectioned
            )
        )
    ]

    if former_spans:
        out = [
            o for o in out
            if not any(o.start < f_end and f_start < o.end for f_start, f_end in former_spans)
        ]
    return out


def _merge_overlapping(spans: list[_Occurrence]) -> list[_Occurrence]:
    """Collapse occurrences of ONE citation that describe the same text.

    Two extractors can both match the same words: "sections 4620 to 4636 of the
    Welfare and Institutions Code" is seen by `find_ranges` and again by
    `find_section_lists`. That is one occurrence of WIC 4620, not two, and
    counting it twice would inflate `depth` on exactly the citations lawyers
    write most carefully. Overlapping spans within the same (code, section) are
    therefore merged; the earliest-starting, most specific one survives.
    """
    kept: list[_Occurrence] = []
    for occ in sorted(spans, key=lambda o: (o.start, -(o.end - o.start))):
        if kept and occ.start < kept[-1].end:
            # The same words seen twice. If one sighting names the code and the
            # other inferred it, the words name it.
            if _is_inferred(kept[-1]) and not _is_inferred(occ):
                kept[-1] = occ
            continue
        kept.append(occ)
    return kept


def _is_declared(occ: _Occurrence) -> bool:
    return occ.form.endswith("-declared")


def _is_inferred(occ: _Occurrence) -> bool:
    """Did either opt-in inference supply this one, not words beside it?"""
    return _is_declared(occ) or occ.form == extra.CONSTITUTION_INFERRED


def _section_in_range(section: str, rng: tuple[int, int]) -> bool:
    """Is the integer part of a section number inside [lo, hi]? '82044' -> 82044,
    '18420.1' -> 18420, '330a' -> 330. Non-numeric leaders never qualify."""
    m = re.match(r"\d+", section)
    return m is not None and rng[0] <= int(m.group(0)) <= rng[1]


def extract(
    *texts: str | None,
    default_code: str | None = None,
    default_range: tuple[int, int] | None = None,
    include_declared: bool = False,
    include_bare_articles: bool = False,
) -> list[ExtractedCite]:
    """Extract every citation from one or more text fields.

    Deduplicated on (code, section) -- that pair is the citations table's key.
    An opinion citing § 1090 six times is one ROW for § 1090, now carrying
    `depth = 6`: the count that used to be discarded is the cheapest signal of
    importance available, and it is a count rather than a judgment.

    `quote` and `parenthetical` take the FIRST value found in document order.
    An opinion that quotes a section twice quotes it once for our purposes; the
    stored passage is verbatim either way, and an attorney following it back to
    the document sees the rest.

    `default_code` and `default_range` -- both or neither. A corpus whose
    subject is ONE statute cites it bare: FPPC opinions write "Section 82044."
    and "section 85501 of the Act", never "Government Code section 82044", and
    without this the extractor found nothing in a clean, forty-mention opinion
    (St. Croix, 2005). When set, a section reference with NO explicit code name
    in the prose is attributed to `default_code` **only if** its number falls
    inside `default_range`. The range is what keeps this from being a guess:
    the Political Reform Act is Gov. Code §§ 81000-91015, so a
    bare "Section 82044" in an FPPC document can only be that Act, while a bare
    "Section 1090" or "Section 5.32" in the same document is still declined.
    Default-attributed cites carry a '-bare' form so they can be told apart.

    `include_declared` -- off unless asked for. Appellate opinions name a code
    once ("All further statutory references are to the Penal Code") and then
    cite it bare, so the named-only rule misses about as many section
    references as it keeps. When set, a bare section whose code comes from the
    document's OWN note is kept as well. This is an inference, and it is
    labeled as one in two places so no reader can mistake it for a named cite:

    * `declared_depth` counts the occurrences, out of `depth`, that took their
      code from the note;
    * a citation with no named occurrence at all has `declared_only` true and a
      form ending in '-declared'.

    On 258 published opinions the note agreed with a careful reader 93% of the
    time (`models.Attribution`). The other inferred kinds, "Id." and the code
    most recently mentioned, agreed about half the time and are never kept.
    "Former" sections and the Constitution are left out as before.

    A declared cite is kept only when nothing nearby could own it instead. It
    is declined, never re-attributed, when: the words after it say what it
    belongs to ("section 3 of the Act", "section 1983 of title 42"); another
    code, the Constitution, or a source that is not a California code was
    cited shortly before it; the document names the same number under another
    code; it is a label ("a section 1983 action") or a chapter's first section
    ("commencing with Section 830"); or the document quotes a default-code
    note from somewhere else. These cost recall on purpose.

    Not to be combined with `default_code`: that raises `ValueError`.

    `include_bare_articles` -- off unless asked for. An opinion often names the
    California Constitution once and then writes "article XI, section 5". When
    set, such a cite is kept if the document cites some article of the
    California Constitution by name, in any field. This too is an inference:
    `inferred_depth` counts it, and a citation nothing names has the form
    'constitution-inferred'.

    It is declined when the article names no section; when another constitution,
    another state, a charter, or bylaws is mentioned within a couple of hundred
    characters, or the document cites a charter's or bylaws' articles by number
    anywhere; and when the words around it call the number an old one ("former,"
    "then," "originally," "predecessor"). An old number with no such word beside
    it, as in a quotation from an old case, still gets through: on 661 public
    advisory opinions that was most of what the rule got wrong.
    """
    if (default_code is None) != (default_range is None):
        raise ValueError("default_code and default_range must be given together")
    if include_declared and default_code is not None:
        # Two defaults for the same bare words: the caller's corpus default and
        # the document's own note. Nothing says which should win, and running
        # both stored one cite under two codes.
        raise ValueError("include_declared cannot be combined with default_code")

    fields = [t for t in texts if t]
    bare_articles_ok = (
        include_bare_articles
        and any(extra.names_a_california_article(t) for t in fields)
        and not any(extra.numbers_another_documents_articles(t) for t in fields)
    )

    per_key: dict[tuple[str, str], list[_Occurrence]] = {}
    for field_no, text in enumerate(texts):
        if not text:
            continue
        for occ in _occurrences(
            text, field_no, default_code, default_range, include_declared, bare_articles_ok
        ):
            per_key.setdefault((occ.code, occ.section), []).append(occ)

    out: list[ExtractedCite] = []
    for (code, section), spans in per_key.items():
        # Merge WITHIN a text field only: an offset in `question` and the same
        # offset in `full_text` describe different words, so comparing them
        # would merge unrelated occurrences.
        merged: list[_Occurrence] = []
        for field_no in sorted({o.field_no for o in spans}):
            merged += _merge_overlapping([o for o in spans if o.field_no == field_no])
        merged.sort(key=lambda o: (o.field_no, o.start))

        # A citation the text names anywhere is described by that naming; the
        # declared form and raw are used only when nothing else exists.
        declared_depth = sum(1 for o in merged if _is_declared(o))
        first = next((o for o in merged if not _is_inferred(o)), merged[0])
        quote = next(
            (q for q in (context.find_quote(o.text, o.end) for o in merged) if q), None
        )
        paren = next(
            (p for p in (context.find_parenthetical(o.text, o.end) for o in merged) if p),
            None,
        )
        out.append(
            ExtractedCite(
                code=code, section=section, form=first.form,
                verifiable=first.verifiable, raw=first.raw,
                depth=len(merged), quote=quote, parenthetical=paren,
                declared_depth=declared_depth,
                inferred_depth=sum(
                    1 for o in merged if o.form == extra.CONSTITUTION_INFERRED
                ),
            )
        )
    return out
