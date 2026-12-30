"""Citation extraction.

Most strings below were taken from published AG opinions and FPPC letters, not
invented. The plural forms in particular cost 70% of that corpus its citations
on the first run, when the scanner anchored on them and the strict parser then
rejected them.
"""

from __future__ import annotations

import pytest

from ca_citations import extract, scan
from ca_citations.extra import find_commencing, find_constitution


def codes(text: str) -> set[tuple[str, str]]:
    return {(c.code, c.section) for c in extract(text)}


# --- the singular form the scanner always handled ----------------------------

def test_singular_section_with_code_before() -> None:
    assert ("GOV", "71180") in codes("Under Government Code section 71180, does…")


def test_singular_section_with_code_after() -> None:
    """The dominant California drafting form."""
    assert ("PUC", "241") in codes("Section 241 of the Public Utilities Code")


# --- plural lists: the big gap ----------------------------------------------

@pytest.mark.parametrize(
    "text,expected",
    [
        ("a device proscribed by Penal Code sections 330a and 330.1?",
         {("PEN", "330a"), ("PEN", "330.1")}),
        ("In view of Health and Safety Code sections 8961.2 and 8961.3",
         {("HSC", "8961.2"), ("HSC", "8961.3")}),
        ("Do sections 9220.5 and 9221 of the Business and Professions Code apply?",
         {("BPC", "9220.5"), ("BPC", "9221")}),
    ],
)
def test_plural_section_lists(text: str, expected: set) -> None:
    assert expected <= codes(text)


def test_letter_suffixed_section_numbers_survive() -> None:
    """Penal Code 330a -- the letter is part of the number, not noise."""
    assert ("PEN", "330a") in codes("Penal Code sections 330a and 330.1")


# --- ranges: first section only ---------------------------------------------

@pytest.mark.parametrize(
    "text,first",
    [
        ("Welfare and Institutions Code sections 4620–4636?", ("WIC", "4620")),   # en dash
        ("Gov. Code sections 54950-54962", ("GOV", "54950")),                     # hyphen
        ("Sections 81000 to 91015, inclusive, of the Government Code", ("GOV", "81000")),
    ],
)
def test_ranges_record_the_first_section_only(text: str, first: tuple) -> None:
    """Storing every section of a range would drown the table."""
    got = codes(text)
    assert first in got
    assert len(got) == 1


# --- "commencing with", on either side of the code name ----------------------

def test_commencing_with_trailing_code() -> None:
    assert ("GOV", "87100") in codes(
        "Chapter 4 (commencing with Section 87100) of the Government Code"
    )


def test_commencing_with_leading_code_and_section_glyph() -> None:
    """From opinion 81-402: no chapter opener, a § rather than the word."""
    out = find_commencing("the Harbors and Navigation Code (commencing with § 500)")
    assert [(c.code, c.section) for c in out] == [("HNC", "500")]


# --- California Constitution -------------------------------------------------

def test_article_written_without_a_space() -> None:
    """'XIIIA' and 'XIII A' are the same article -- Prop 13."""
    assert ("CONS", "XIII A") in codes("article XIIIA of the Constitution")


def test_article_with_section() -> None:
    assert ("CONS", "XIII A-4") in codes("special taxes under article XIII A, section 4")


def test_prop_218_article() -> None:
    out = find_constitution("Cal. Const., art. XIII D, § 6")
    assert ("CONS", "XIII D-6") in {(c.code, c.section) for c in out}


# --- California Code of Regulations ------------------------------------------

@pytest.mark.parametrize(
    "text,expected",
    [
        ("regulations at 2 CCR § 18700", ("CCR-2", "18700")),
        ("Cal. Code Regs., tit. 14, § 15332", ("CCR-14", "15332")),
    ],
)
def test_ccr(text: str, expected: tuple) -> None:
    assert expected in codes(text)


def test_ccr_titles_6_and_24_are_flagged_unverifiable() -> None:
    """Title 6 is empty and Title 24 publishes separately, so neither can be
    checked against the official CCR. Store, but say so."""
    got = {c.section: c.verifiable for c in extract("Cal. Code Regs., tit. 24, § 1")}
    assert got == {"1": False}


# --- discipline --------------------------------------------------------------

def test_unknown_code_is_declined_not_guessed() -> None:
    """Precision beats recall: never invent a citation."""
    assert codes("sections 100 and 200 of the Imaginary Code") == set()


def test_federal_citations_are_out_of_scope() -> None:
    assert codes("pursuant to 18 United States Code section 5021") == set()


def test_deduplicated_on_code_and_section() -> None:
    """The citations table is keyed on (document, code, section); an opinion
    citing § 1090 six times is one citation."""
    text = "Section 1090 applies. Under Government Code section 1090, and again § 1090."
    assert len([c for c in extract(text) if c.section == "1090"]) == 1


def test_extract_accepts_multiple_fields_and_skips_none() -> None:
    got = codes("Government Code section 1090") | {
        (c.code, c.section) for c in extract("Gov. Code, § 1091.5", None, "")
    }
    assert ("GOV", "1090") in got and ("GOV", "1091.5") in got


def test_constitution_uses_the_scanner_code_not_a_second_spelling() -> None:
    """One authority, one code. An early draft emitted 'CONST' while
    the scanner emits 'CONS', so the same article landed under two
    codes and no single query could find it."""
    got = {c.code for c in extract("article XIII A, section 4 of the Constitution")}
    assert got == {"CONS"}


def test_bare_constitution_sections_are_dropped() -> None:
    """A scanner once reported 'article XI, section 7' as ('CONS','7') with no
    article. Every Constitution article restarts its numbering, so a
    bare section is ambiguous -- art. VII § 7 and art. XI § 7 are unrelated.
    Only the article-qualified form is stored."""
    got = codes("Under article XI, section 7 of the California Constitution, a city may")
    assert ("CONS", "XI-7") in got
    assert ("CONS", "7") not in got


def test_one_authority_one_identity() -> None:
    """No Constitution provision may appear under two representations."""
    for text in (
        "Cal. Const., art. XIII D, § 6",
        "article XIII A, section 4",
        "art. XI, section 7 of the Constitution",
    ):
        cons = [c for c in extract(text) if c.code == "CONS"]
        assert len(cons) == 1, f"{text!r} produced {cons}"


# --- AG reporter citations (the in-corpus graph) -----------------------------

def test_finds_ag_citations_including_every_typo_variant() -> None:
    from ca_citations.extra import find_ag_citations
    text = (
        "See 85 Ops.Cal.Atty.Gen. 60, 62 (2002); 73 Ops.Cal.Atty.Gen. 183 (1990); "
        "70 Cal.Ops.Atty.Gen. 250; 62 Ops.Cal.Att.Gen. 585; 90 Ops.CaI.Atty.Gen. 12; "
        "62 OpsCal.Atty.Gen. 504. Not a cite: Government Code section 1090."
    )
    assert {(c.volume, c.page) for c in find_ag_citations(text)} == {
        (85, 60), (73, 183), (70, 250), (62, 585), (90, 12), (62, 504)
    }


def test_a_rejected_near_match_does_not_swallow_the_next_citation() -> None:
    """re.finditer does not back up, so a loose pattern validated after the
    fact consumes the text it rejected. This cost a real citation before the
    reporter name was made specific in the regex itself."""
    from ca_citations.extra import find_ag_citations
    text = "Government Code section 1090. Also 62 Ops.Cal.Atty.Gen. 822."
    assert (62, 822) in {(c.volume, c.page) for c in find_ag_citations(text)}


def test_page_break_furniture_is_stripped() -> None:
    """When a citation spans a page break, the running footer (footnote number
    plus the opinion's own file number) lands in the middle of it. Without
    stripping, '892' reads as the volume instead of 37."""
    from ca_citations.extra import find_ag_citations
    text = "a member of a city council (37 2. 90-892 Ops.Cal.Atty.Gen. 21, 22 (1961)"
    assert [(c.volume, c.page) for c in find_ag_citations(text)] == [(37, 21)]


# --- corpus default for bare sections (FPPC) ----------------------------------
#
# FPPC documents cite the Political Reform Act bare -- "Section 82044.",
# "section 85501 of the Act" -- so the strict scanner finds nothing in a clean,
# forty-mention opinion. The default is range-guarded to the Act's own
# sections, Gov. Code §§ 81000-91015, so it cannot reach.

PRA = dict(default_code="GOV", default_range=(81000, 91015))


def test_bare_section_is_declined_without_a_default() -> None:
    assert codes("A gift is defined in Section 82028.") == set()


def test_bare_section_inside_the_range_takes_the_default() -> None:
    cites = extract("A gift is defined in Section 82028.", **PRA)
    got = {(c.code, c.section, c.form) for c in cites}
    assert got == {("GOV", "82028", "section-bare")}


def test_bare_section_outside_the_range_is_still_declined() -> None:
    text = "Section 1090 forbids it, and Section 5.32 of the Municipal Code applies."
    assert {(c.code, c.section) for c in extract(text, **PRA)} == set()


def test_named_code_still_wins_over_the_default() -> None:
    text = "Elections Code section 82000 is not the Act."
    assert {(c.code, c.section) for c in extract(text, **PRA)} == {("ELEC", "82000")}


def test_of_the_act_phrasing() -> None:
    text = "Does section 85501 of the Political Reform Act bar the payment?"
    assert {(c.code, c.section) for c in extract(text, **PRA)} == {("GOV", "85501")}


def test_bare_plural_lists_and_ranges_take_the_default_within_range() -> None:
    text = "See Sections 84200 and 84211, and Sections 87100 through 87103."
    got = {(c.code, c.section) for c in extract(text, **PRA)}
    assert got == {("GOV", "84200"), ("GOV", "84211"), ("GOV", "87100")}


def test_default_requires_its_range() -> None:
    with pytest.raises(ValueError):
        extract("Section 82028.", default_code="GOV")


def test_ccr_spelled_out_title_and_section() -> None:
    text = "the Commission's regulation at California Code of Regulations, title 2, section 18420.1"
    assert ("CCR-2", "18420.1") in codes(text)
    assert ("CCR-2", "18420.1") in codes("under Code of Regulations, title 2, section 18420.1,")


# --- plain English words are not code names ------------------------------------
#
# The code resolver knows "family", "elections", "water" as code names.
# In prose those words precede a section marker constantly and mean nothing.

def test_plain_word_before_section_is_not_a_code() -> None:
    text = "gifts to a member of his or her immediate family. Section 82029 includes the spouse."
    assert codes(text) == set()
    # Under the FPPC default the section is the Act's, not the Family Code's.
    assert {(c.code, c.section) for c in extract(text, **PRA)} == {("GOV", "82029")}


def test_plain_word_elections_is_not_a_code() -> None:
    text = "active in both local and statewide special elections. (section 85305)"
    assert {(c.code, c.section) for c in extract(text, **PRA)} == {("GOV", "85305")}


def test_explicit_code_names_still_resolve() -> None:
    assert codes("as defined in Family Code section 297.5") == {("FAM", "297.5")}
    assert codes("Elections Code Sections 12400-12407 apply") == {("ELEC", "12400")}
    assert codes("Water Code section 79422(d) controls") == {("WAT", "79422")}
    assert codes("fees under CCP § 1021.5") == {("CCP", "1021.5")}


def test_plain_word_before_a_plural_list_is_not_a_code() -> None:
    text = "reported by the official's family. Sections 82030 and 82034 define income."
    assert codes(text) == set()
    got = {(c.code, c.section) for c in extract(text, **PRA)}
    assert got == {("GOV", "82030"), ("GOV", "82034")}


# --- precision rules against the shared scanner (added 2026-11-07) ----------
# The shared scanner infers codes from context and flags "former" sections.
# This index stores only what a document names, as the current section.

def test_former_section_is_not_indexed_as_the_current_section() -> None:
    assert codes("Former Government Code section 6254 exempted those records.") == set()


def test_former_plural_list_is_not_indexed_by_the_pattern_extractors_either() -> None:
    assert codes("former Government Code sections 6254 and 6255 exempted them.") == set()


def test_former_bare_cite_is_not_indexed_under_the_corpus_default() -> None:
    cites = extract("Under former section 82044, the rule differed.", **PRA)
    assert {(c.code, c.section) for c in cites} == set()


def test_current_cite_beside_a_former_one_is_kept() -> None:
    got = codes(
        "Former Government Code section 6254 is now Government Code section 7920.000."
    )
    assert got == {("GOV", "7920.000")}


def test_carried_forward_code_is_not_indexed() -> None:
    assert codes("The Government Code governs here. Section 54953 requires notice.") == set()


def test_id_short_form_is_not_indexed() -> None:
    got = codes("(Gov. Code, § 54953.) It must be posted. (Id., § 54954.2.)")
    assert got == {("GOV", "54953")}


def test_document_default_note_is_not_indexed() -> None:
    text = (
        "Section 1001.36 permits diversion.\n\n1 All further statutory "
        "references are to the Penal Code."
    )
    assert codes(text) == set()


# --- the document's own default note, when the caller asks for it -------------
#
# Off by default (the test above). With include_declared, a bare section under
# "All further statutory references are to the X Code" is kept and labeled,
# unless something nearby could own it instead. The texts follow the shapes in
# test_scanner.py; the sentences are invented, not taken from opinions.

_GOV_NOTE = (
    "Claims must be presented first. (§ 911.2, subd. (a).) The claim was late. "
    "(§ 945.4.) Government Code section 911.2 sets the time. (§ 911.2.) "
    "A different rule governs relief from default, and the trial court applied it "
    "after a full hearing at which both sides appeared and argued the question at "
    "length before the matter was submitted. Code of Civil Procedure section 473 "
    "does not help.\n\n"
    "1 All further statutory references are to the Government Code unless "
    "otherwise indicated."
)
_PEN = " All further statutory references are to the Penal Code."


def _declared(text: str) -> dict[tuple[str, str], tuple[str, int, int]]:
    return {
        (c.code, c.section): (c.form, c.depth, c.declared_depth)
        for c in extract(text, include_declared=True)
    }


def _inferred(text: str) -> set[tuple[str, str]]:
    return {
        (c.code, c.section)
        for c in extract(text, include_declared=True) if c.declared_depth
    }


def test_declared_default_is_kept_and_labeled_when_asked_for() -> None:
    got = _declared(_GOV_NOTE)
    # Cited only bare: every occurrence is inferred, and the form says so.
    assert got[("GOV", "945.4")] == ("section-declared", 1, 1)
    # Named once and cited bare twice: a named row, with the inferred share counted.
    assert got[("GOV", "911.2")] == ("section", 3, 2)
    # A code named beside its section is untouched by the note.
    assert got[("CCP", "473")] == ("section", 1, 0)
    assert set(got) == {("GOV", "945.4"), ("GOV", "911.2"), ("CCP", "473")}


def test_declared_only_flag_and_raw() -> None:
    by_key = {(c.code, c.section): c for c in extract(_GOV_NOTE, include_declared=True)}
    assert by_key[("GOV", "945.4")].declared_only
    assert not by_key[("GOV", "911.2")].declared_only
    assert "Government Code section 911.2" in by_key[("GOV", "911.2")].raw


def test_declared_default_changes_nothing_unless_asked_for() -> None:
    plain = extract(_GOV_NOTE)
    assert {(c.code, c.section, c.depth, c.declared_depth) for c in plain} == {
        ("GOV", "911.2", 1, 0), ("CCP", "473", 1, 0),
    }


@pytest.mark.parametrize(
    "text,expected",
    [
        ("Defendant was convicted of robbery. (§ 211.) He appealed." + _PEN,
         {("PEN", "211")}),
        ("The court reduced it under section 17, subdivision (b)." + _PEN,
         {("PEN", "17")}),
        ("Under subdivision (a) of section 1170, the term is fixed." + _PEN,
         {("PEN", "1170")}),
        ("Sections 187 and 189 define the offense." + _PEN,
         {("PEN", "187"), ("PEN", "189")}),
        # The same code named just before does not put a bare cite in doubt.
        ("Penal Code section 459 was charged. The jury convicted. (§ 459.) "
         "See also section 460." + _PEN,
         {("PEN", "459"), ("PEN", "460")}),
    ],
)
def test_declared_cites_with_nothing_else_nearby_are_kept(
    text: str, expected: set[tuple[str, str]]
) -> None:
    assert _inferred(text) == expected


def test_declared_default_never_keeps_id_or_carried_codes() -> None:
    text = (
        "The Government Code governs here. Section 54953 requires notice. "
        "(Gov. Code, § 54954.) It must be posted. (Id., § 54954.2.)"
    )
    assert set(_declared(text)) == {("GOV", "54954")}


def test_declared_default_leaves_out_former_sections() -> None:
    text = (
        "Under former section 6254 the record was exempt. Section 7920.000 "
        "now applies.\n\n1 Undesignated statutory references are to the "
        "Government Code."
    )
    assert set(_declared(text)) == {("GOV", "7920.000")}


def test_declared_default_to_a_local_code_gives_nothing() -> None:
    text = (
        "The permit was denied under section 12.22.\n\n3 Undesignated section "
        "references are to the Los Angeles Administrative Code."
    )
    assert _declared(text) == {}


# A bare cite is declined, never re-attributed, when something nearby could own
# it. Every one of these gave a wrong row before the guards (review of
# 2026-12-06): a section stored under the note's code that the text cites to
# another code, to another sovereign's law, or to no statute at all.
def _note(code: str) -> str:
    return f" All further statutory references are to the {code}."


@pytest.mark.parametrize(
    "text",
    [
        # another California code cited just before
        "Vehicle Code section 23152 and section 23153 were charged." + _PEN,
        "Welfare and Institutions Code sections 300, 361 and 366.26. "
        "Section 366.26 hearing." + _PEN,
        "Welf. & Inst. Code, § 300. Section 300, subdivision (b)." + _note("Family Code"),
        "Civil Code section 47 and section 48a." + _note("Code of Civil Procedure"),
        "(Bus. & Prof. Code, §§ 17200, 17500.) Sections 17203 and 17204."
        + _note("Civil Code"),
        # the Constitution
        "(Cal. Const., art. I, § 13.) Section 13 also." + _PEN,
        "Article XIII D, section 6 governs. Section 6, subdivision (b)."
        + _note("Government Code"),
        # the words after it say what it belongs to
        "Section 1983 of title 42 of the United States Code." + _PEN,
        "See section 2254 of title 28." + _PEN,
        "Section 1 of the bill amended it. Section 2 of Proposition 47 says so." + _PEN,
        "See section 3 of the Act; Section 5 of the Voting Rights Act; section 8 "
        "of the lease." + _PEN,
        # a label, not a cite
        "He brought a section 1983 action." + _PEN,
        # a source that is not a California code
        "Restatement Second of Torts, section 402A. See 6 Witkin, section 12." + _PEN,
        "Nevada Revised Statutes section 200.030 differs." + _PEN,
        "Texas Penal Code section 19.02 differs. section 19.03 too." + _PEN,
        "All further statutory references are to the Penal Code. "
        "Texas Penal Code section 19.02 differs. Section 187 applies.",
        "Los Angeles Municipal Code section 12.22 and section 12.24." + _PEN,
        # a chapter's first section
        "Chapter 2 (commencing with Section 830) of Title 3." + _PEN,
        # a note quoted from another opinion governs nothing here
        'The court said: "All further statutory references are to the Evidence '
        'Code." Penal Code section 187. Section 189.',
    ],
)
def test_a_declared_cite_something_else_could_own_is_declined(text: str) -> None:
    assert _inferred(text) == set()


# Real passages. A sample of 80 inferred rows from published California
# opinions was read against the text (2026-12-06) and seven were wrong; each is here
# with the opinion's own words and its own default-code note.
_REAL_WRONG = [
    # an abbreviation for another body of law sits against the anchor
    ("usable marijuana must be returned immediately upon a determination that it "
     "was medical marijuana. (ORS § 475.323, subd. (2); see State v. Kama (2002) "
     "178 Or.App. 561 [39 P.3d 866].)\n\n1 All further statutory references are to "
     "the Health and Safety Code, unless otherwise indicated."),
    ("3 All further statutory references are to the Health and Safety Code except "
     "as otherwise specified. 4 Appellants also point to LAMC section 3.28.100, "
     "which states that \u201c[c]laims for the refund of taxes imposed pursuant to the "
     "provisions of this chapter shall be governed\u201d by state law."),
    # the close of a treatise's parenthetical sits against the anchor
    ("2 All further statutory references will be to the Penal Code unless otherwise "
     "indicated. (In re Clark (1993) 5 Cal.4th 750, 783-784, fn. 20 [21 Cal.Rptr.2d "
     "509, 855 P.2d 729]; see also Appellate Defenders, Inc., California Criminal "
     "Appellate Practice Manual (July 2007 rev.) §§ 8.2, 8.3 [appointed counsel "
     "\u201care expected\u201d to investigate].)"),
    # "section N of the <not a code>", then the bare number again
    ("3 Subsequent undesignated statutory citations are to the Code of Civil "
     "Procedure. As amended over the years, this forfeiture provision, titled "
     "\u201cUnclaimed Benefits and Accumulations,\u201d is currently found in section "
     "12.10 of the Plan (section 12.10). The section states in full what happens "
     "to unclaimed benefits."),
    ("All further statutory references are to the Elections Code unless otherwise "
     "indicated. Georgia v. Ashcroft is inapposite in many ways. It interpreted "
     "section 5 of the federal Voting Rights Act, not section 2. These sections "
     "combat different evils and, accordingly, impose different duties. (Id. at "
     "pp. 477\u2013478.) Section 5 deals with \u201cretrogression,\u201d id. at p. 477, "
     "which is not a subject of the California Voting Rights Act."),
    # a list of sections that names its code only at the end
    ("All further statutory references are to the Welfare and Institutions Code "
     "unless otherwise indicated. The statute reaches \u201ca felony violation of "
     "paragraph (2) of subdivision (a) of Section 261, paragraph (1) of subdivision "
     "(a) of Section 262, Section 264.1, subdivision (a) or (b) of Section 288, or "
     "subdivision (a) of Section 289 of the Penal Code, or sodomy or oral copulation "
     "in violation of Section 286 or 288a of the Penal Code.\u201d"),
    # a regulation quoted at length, citing itself
    ("2 All undesignated statutory references in this opinion are to the Public "
     "Resources Code. 3 Which we reproduce now: \u201c(e) When the agency decides "
     "whether to approve the project, the decision-making body shall consider the "
     "previous EIR as revised by the supplemental EIR. A finding under Section 15091 "
     "shall be made for each significant effect shown in the previous EIR as "
     "revised.\u201d"),
]


@pytest.mark.parametrize("text", _REAL_WRONG)
def test_real_passages_that_were_stored_wrongly_are_declined(text: str) -> None:
    assert _inferred(text) == set()


def test_the_new_guards_leave_an_opinions_own_bare_cites_alone() -> None:
    # Real passages from the same sample that were read as supported.
    text = (
        "1 All further statutory references are to the Penal Code unless otherwise "
        "noted. He pleaded guilty to voluntary manslaughter (§ 192; count I) for "
        "Ouk\u2019s death. He also pleaded guilty to shooting at an occupied building "
        "(§ 246; count II). However, section 1213 provides that a certified copy "
        "must be furnished. Section 1118 governs a court trial. Once paternity is "
        "established under the Uniform Parentage Act (UPA) (§ 7600 et seq.), the "
        "question changes."
    )
    assert _inferred(text) == {
        ("PEN", "192"), ("PEN", "246"), ("PEN", "1213"), ("PEN", "1118"), ("PEN", "7600"),
    }


def test_a_capitalized_section_inside_quoted_statutory_text_is_declined() -> None:
    # The price of the guard: this one was a correct reading (the quoted statute
    # is in the declared code), and it is now declined with the wrong ones.
    text = (
        "Unlabeled statutory citations are to the Welfare and Institutions Code. "
        "The provision states: \u201cIf a child is placed into the temporary custody "
        "of a county welfare department pursuant to Section 306 or county probation "
        "department pursuant to Section 307, the county welfare department has a "
        "duty to inquire.\u201d"
    )
    assert _inferred(text) == set()


# From an independent review of the guards above (2026-12-06). These sentences
# are constructed in the shapes opinions use; they are not quotations.
@pytest.mark.parametrize(
    "text",
    [
        # a list that says at its end what it belongs to
        "See sections 1981 and 1983 of title 42." + _PEN,
        "Sections 2 and 3 of Senate Bill 1437 changed the law." + _PEN,
        "The measure, in sections 2, 3, and 4 of Senate Bill No. 1437, changed it." + _PEN,
        "He cited section 300 and section 361, both of the Welfare and Institutions "
        "Code." + _PEN,
        "He cited sections 300 and 361 under the Welfare and Institutions Code." + _PEN,
        "It covers Section 261, Section 262, Section 264.1, Section 286, Section 288, "
        "and Section 289.5 of the Penal Code." + _note("Welfare and Institutions Code"),
        # an abbreviation, with or without the comma
        "(LAMC, § 41.18, subd. (d).)" + _PEN,
        "Compare ORS, section 475.323." + _PEN,
        # a title against the anchor
        "See N.Y. Penal Law § 70.02 for the rule." + _PEN,
        "The Guidelines section 15091 requires findings." + _PEN,
        # a private instrument or a local code
        "The city\u2019s zoning code section 17.24 bars the use." + _PEN,
        "The Agreement provides in section 12 that disputes are arbitrated." + _PEN,
        "The lease, at section 12, requires notice." + _PEN,
        "The CC&R\u2019s section 7.1 forbids it." + _PEN,
        "The policy\u2019s section 5 excludes it." + _PEN,
        "The Plan, in section 12.10, says so." + _PEN,
    ],
)
def test_more_cites_something_else_owns_are_declined(text: str) -> None:
    assert _inferred(text) == set()


@pytest.mark.parametrize(
    ("text", "section"),
    [
        # "Section" opens a sentence after a citation's closing parenthesis
        ("(People v. Jones (2012) 54 Cal.4th 350, 358.) Section 654 does not bar it.", "654"),
        ("(Id. at p. 5.) Section 654 does not bar it.", "654"),
        ("(See Section 654; People v. Jones, supra, 54 Cal.4th at p. 358.)", "654"),
        ("The court ruled. Thus, Section 654 bars the term.", "654"),
        ("The statute\u2014Section 654\u2014bars it.", "654"),
        # headings
        ("A. The Trial Court Erred Under Section 654\nDefendant contends otherwise.", "654"),
        ("II. Section 1170.95 Petition\nDefendant filed it.", "1170.95"),
        # an acronym that only ends the sentence before
        ("The motion was filed by the DA. Section 1385 permits dismissal.", "1385"),
        # "of this code" is the declared code speaking of itself
        ("It applies \u201cas provided in subdivision (h) of section 1170 of this "
         "code.\u201d Under section 1170, subdivision (h), he served the term.", "1170"),
        # a bill's own section number does not taint the code section it amends
        ("Section 4 of Senate Bill No. 1437 amended section 188 to require malice.", "188"),
        ("The court denied the motion. Under section 654, the term is stayed.", "654"),
        ("The court denied Smith\u2019s section 995 motion.", "995"),
        ("He was convicted of robbery (count 2; § 211) and burglary.", "211"),
    ],
)
def test_ordinary_bare_cites_survive_the_guards(text: str, section: str) -> None:
    assert ("PEN", section) in _inferred(_PEN.strip() + " " + text)


@pytest.mark.parametrize(
    "noise",
    ["1." * 40 + "x.", "§" * 60 + " x", " " * 400 + "x", "(a) " * 80 + "x"],
)
def test_a_long_run_after_a_declared_cite_is_read_once(noise: str) -> None:
    import time

    start = time.perf_counter()
    extract(_PEN.strip() + " See section 211 " + noise, include_declared=True)
    assert time.perf_counter() - start < 0.5


def test_the_document_naming_a_number_under_another_code_declines_it() -> None:
    far = " The parties then briefed the remaining issues over several months." * 5
    text = "Vehicle Code section 23152 was charged." + far + " (§ 23152.)" + _PEN
    assert _inferred(text) == set()
    assert ("VEH", "23152") in codes(text)


def test_declared_cannot_be_combined_with_a_corpus_default() -> None:
    with pytest.raises(ValueError, match="include_declared"):
        extract("Section 82044.", default_code="GOV", default_range=(81000, 91015),
                include_declared=True)


@pytest.mark.parametrize(
    "text",
    [
        "Proposition 218 added Cal. Const., art. XIII D, § 6.",
        # The forward form is the one that exercises the scanner's CONS path:
        # find_constitution sees only "article XIII D" here.
        "Notice is required by section 6 of article XIII D of the California Constitution.",
    ],
)
def test_constitution_from_scanner_and_pattern_share_one_identity(text: str) -> None:
    """One authority, one row: never 'XIII D-6' beside an article-only 'XIII D'."""
    cites = [c for c in extract(text) if c.code == "CONS"]
    assert [(c.code, c.section, c.depth) for c in cites] == [("CONS", "XIII D-6", 1)]


def test_csm_abbreviations_now_reach_the_index() -> None:
    """These forms never resolved in the older copy of the parser."""
    assert codes("See Pub. Resources Code section 21080, subd. (b).") == {("PRC", "21080")}
    assert codes("Under Code of Civil Procedure section 473, relief.") == {("CCP", "473")}
    assert codes("Business & Professions Code section 17200 applies.") == {("BPC", "17200")}


def test_scanner_range_is_stored_as_form_range() -> None:
    (cite,) = extract("Gov. Code sections 54950-54962 apply.")
    assert (cite.code, cite.section, cite.form) == ("GOV", "54950", "range")


# --- found in review, 2026-11-07 ---------------------------------------------

@pytest.mark.parametrize(
    "text,expected",
    [
        ("Penal Code sections 187 and 82044 apply.", {("PEN", "187"), ("PEN", "82044")}),
        (
            "Elections Code sections 2150, 18000, and 85305",
            {("ELEC", "2150"), ("ELEC", "18000"), ("ELEC", "85305")},
        ),
    ],
)
def test_list_member_of_another_code_never_takes_the_corpus_default(
    text: str, expected: set
) -> None:
    """A list item's raw is just its number; the code name is on the first
    citation of the reference, and it is explicit."""
    cites = extract(text, **PRA)
    assert {(c.code, c.section) for c in cites} == expected


@pytest.mark.parametrize(
    "text",
    [
        "Gov. Code sections 54950, 54953, and 54954",
        "sections 54950, 54953, and 54954 of the Government Code",
    ],
)
def test_every_member_of_a_named_list_is_indexed(text: str) -> None:
    assert codes(text) == {("GOV", "54950"), ("GOV", "54953"), ("GOV", "54954")}


def test_list_member_after_a_nested_range_is_indexed() -> None:
    assert codes("Gov. Code sections 54950, 54952-54954, and 54960") == {
        ("GOV", "54950"), ("GOV", "54952"), ("GOV", "54960"),
    }


def test_id_pointing_at_another_code_is_not_a_bare_default_cite() -> None:
    cites = extract("Elections Code § 18000. Id., § 84308.", **PRA)
    assert {(c.code, c.section) for c in cites} == {("ELEC", "18000")}


def test_id_pointing_at_the_default_code_is_still_a_bare_default_cite() -> None:
    cites = extract("Gov. Code § 82000. Id., § 84308.", **PRA)
    assert ("GOV", "84308", "section-bare") in {(c.code, c.section, c.form) for c in cites}


def test_code_named_in_the_previous_sentence_is_not_indexed() -> None:
    assert codes("We look to the Government Code. (§ 54953.)") == set()


# --- other bodies of law that share a California code's name (2026-11-11) -----
# The index must hold none of these. Every sentence is invented.


@pytest.mark.parametrize(
    "text",
    [
        "The court applied Texas Penal Code section 19.02.",
        "See Texas Government Code section 311.021.",
        "Model Penal Code section 2.02 defines purpose.",
        "Uniform Commercial Code section 2-207 governs the forms.",
        "Uniform Probate Code section 2-503 excuses the defect.",
        "He was charged under Penal Code section 2,235.",
    ],
)
def test_cites_to_other_law_are_not_indexed(text: str) -> None:
    assert extract(text) == []


def test_californias_commercial_code_is_indexed_under_either_name() -> None:
    text = (
        "Uniform Commercial Code section 2207 governs; see also California "
        "Uniform Commercial Code section 9403 and Cal. U. Com. Code, § 2314."
    )
    assert sorted((c.code, c.section) for c in extract(text)) == [
        ("COM", "2207"), ("COM", "2314"), ("COM", "9403"),
    ]


def test_plural_lists_are_indexed_as_before() -> None:
    assert sorted((c.code, c.section) for c in extract("Penal Code sections 2, 235 and 240")) == [
        ("PEN", "2"), ("PEN", "235"), ("PEN", "240"),
    ]


# --- which constitution, and whose article (2026-11-11) -----------------------
# Every sentence is invented.


@pytest.mark.parametrize(
    "text",
    [
        "(U.S. Const., art. I, § 10.)",
        "article I, section 8 of the United States Constitution",
        "the supremacy clause of article VI of the United States Constitution",
        "the case and controversy language of article III of the federal Constitution",
        "By section 3 of article III of the constitution of the United States it is provided",
        "under the United States Constitution (art. IV), and that the judgment",
    ],
)
def test_federal_constitution_articles_are_not_indexed(text: str) -> None:
    assert extract(text) == []


@pytest.mark.parametrize(
    "text",
    [
        "By article VI of the city charter, a department was created.",
        "the county has, in article VII of its charter, provided for a board",
        "jurisdiction was retained in article XIV of the reorganization plan",
        "Medical Staff Bylaws (1971) art. III, § 2(a), p. 7.",
        "sections 82.04 and 82.05 of chapter 8, article II, and sections 86.11",
    ],
)
def test_an_article_of_some_other_document_is_not_indexed(text: str) -> None:
    assert extract(text) == []


def test_a_bare_numbered_article_is_not_indexed() -> None:
    """Nothing in the sentence says whose article IV this is. A lost cite, by
    design: precision beats recall for anything persisted."""
    assert extract("article IV, section 1, relating to the initiative power") == []


@pytest.mark.parametrize(
    "text,key",
    [
        ("(Cal. Const., art. XIII D, § 6, subd. (b).)", "XIII D-6"),
        ("article I, section 7 of the California Constitution", "I-7"),
        ("The California Constitution (art. I, § 8) forbids it.", "I-8"),
        ("section 6 of article XI of the Constitution", "XI-6"),
        ("(Const., art. XI, sec. 8)", "XI-8"),
        ("article XVIII, section 3, of the Constitution expressly declares", "XVIII-3"),
        ("article XI, section 7 of the state Constitution", "XI-7"),
        ("article XIII A, section 3, subdivision (b), of the Constitution", "XIII A-3"),
        # A lettered article needs no name beside it.
        ("special taxes under article XIII A, section 4", "XIII A-4"),
        ("the voter-approval requirements of article XIII C apply", "XIII C"),
        # Beside a federal cite, the California one is still indexed.
        ("(U.S. Const., 14th Amend., § 1; Cal. Const., art. I, § 7.)", "I-7"),
        ("(Cal. Const., art. I, § 19; U.S. Const., 4th Amend.)", "I-19"),
    ],
)
def test_california_constitution_cites_are_still_indexed(text: str, key: str) -> None:
    assert [(c.code, c.section) for c in extract(text)] == [("CONS", key)]


@pytest.mark.parametrize(
    "text",
    [
        "a miscarriage of justice. (Cal. Const., art. VI, § 4½.)",
        "under section 4 1/2 of article VI of the Constitution",
        "(Const., art. VI, sec. 41/2.)",
    ],
)
def test_a_fractional_section_is_indexed_at_the_article_only(text: str) -> None:
    """The article is certain; the whole-numbered section would be wrong."""
    assert [(c.code, c.section) for c in extract(text)] == [("CONS", "VI")]


def test_a_lettered_constitution_section_keeps_its_letter() -> None:
    """Section 1a is not section 1."""
    got = [(c.code, c.section) for c in extract("by article VI, section 1a, of the Constitution")]
    assert got == [("CONS", "VI-1a")]


# --- an article tied to California's Constitution by its sentence (2026-12-26) --
# The positive cases are taken from published opinions and letters, shortened.
# The traps are invented, in the forms that occur.


def articles(text: str) -> set[str]:
    return {section for code, section in codes(text) if code == "CONS"}


@pytest.mark.parametrize(
    "text,expected",
    [
        ("the grant of extra “compensation” (Cal. Const., art. IV, § 17; art. XI, § 10 (a)) or",
         {"IV-17", "XI-10"}),
        ("(See Cal. Const. art. XI, § 1, subd. (b); art. IX, § 4, subd. (f); §§ 23003, 25207)",
         {"XI-1", "IX-4"}),
        ("the Attorney General and the Administrative Director of the Courts "
         "(Cal. Const., art. V, §§ 11, 13 and art. VI, § 6)", {"V-11", "V-13", "VI-6"}),
        ("(Cal. Const., art. XXI, § 1, subd. (a); see art. IV, § 6; art XIII, § 17.)",
         {"XXI-1", "IV-6"}),
        ("nor the California Constitution (art. I, § 7; art. IV, § 16) precludes legislative "
         "classification", {"I-7", "IV-16"}),
        # A short description after each article.
        ("Various provisions of the California Constitution (e.g., art. V, § 5, vacancies; "
         "art. VI, § 8, Commission on Judicial Performance; art. VI, § 16, subds. (c) and (d), "
         "the courts; art IV, § 20, Fish and Game Commission; art. VII, § 2, State Personnel "
         "Board; art. IX, § 9, subds. (a) and (b), Regents of the University of California; "
         "art. XII, § I, Public Utilities Commission)",
         {"V-5", "VI-8", "VI-16", "VII-2", "IX-9", "XII"}),
        ("(“One or more grand juries shall be drawn”) Cal. Const., art. I, § 23 (“One or more "
         "grand juries shall be drawn and summoned”), art. XI, § 1, subd. (b)", {"I-23", "XI-1"}),
        # The list runs on past an old number, which is not itself indexed.
        ("Cal. Const., art. I, § 4 (free exercise of religion without preference), art. IX, § 8 "
         "(no public money for sectarian or denominational school), art. XVI, § 5 (then art. "
         "XIII, § 24) (no grant of anything to or in aid of any church); art. XVI, § 3 (then, "
         "art. XIII, § 21) (no public money for benefit of private organization)",
         {"I-4", "IX-8", "XVI-5", "XVI-3"}),
        ("a hospital district is an entity covered by Cal. Const., art. XIII, § 25 (now art. "
         "XVI, § 6).", {"XIII-25", "XVI-6"}),
        ("pursuant to Fish and Game Code section 5943 and California Constitution, article I, "
         "section 25 and article X, sections 2 and 4. He also sought", {"I-25", "X-2"}),
        # Invented. What "and" joins is a second source.
        ("(Cal. Const., art. XI, § 5; art. XI, § 7 and Gov. Code, § 37100.)", {"XI-5", "XI-7"}),
        ("(Cal. Const., art. XI, § 5; art. XI, §§ 7 & 9 & Gov. Code, § 37100.)",
         {"XI-5", "XI-7"}),
        ("(Cal. Const., art. I, § 7; art. IV, § 16, and U.S. Const., 14th Amend.)",
         {"I-7", "IV-16"}),
        # A one-word description is not a verb.
        ("(Cal. Const., art. I, § 7 (due process); art. I, § 13 (searches); art. I, § 16, juries; "
         "art. I, § 24.)", {"I-7", "I-13", "I-16", "I-24"}),
        # "Renumbered from": this number is the current one.
        ("(Cal. Const., art. XI, § 5; art. XVI, § 6 (renumbered from art. XIII, § 25).)",
         {"XI-5", "XVI-6"}),
    ],
)
def test_a_list_carries_californias_name(text: str, expected: set[str]) -> None:
    assert articles(text) == expected


@pytest.mark.parametrize(
    "text,expected",
    [
        ("the California Constitution provides in article II, section 10 (a): \"Sec. 10.",
         {"II-10"}),
        ("The California Constitution provides, in article XI, section 7: “A county or city",
         {"XI-7"}),
        ("With regard to the California Constitution specifically, article VII, section 1, "
         "subdivision (b) provides", {"VII-1"}),
        ("as contemplated in the California Constitution at article XVI, section 17 (h).",
         {"XVI-17"}),
        ("of the California Constitution (see now art. IV, § 16, and art. I, § 7) requiring",
         {"IV-16", "I-7"}),
    ],
)
def test_linking_words_carry_californias_name(text: str, expected: set[str]) -> None:
    assert articles(text) == expected


@pytest.mark.parametrize(
    "text",
    [
        # From published opinions. The words say where a provision once stood, or
        # was first put, not where it is.
        "was added to the California Constitution in 1879 as article IV, section 32, which was "
        "the substantive equivalent of article IV, section 17.6 A dominant theme",
        "the due process clause of the California Constitution was found in article I, section 13 "
        "which provided",
        "the CRL became part of the California Constitution as article XIII, section 19, later "
        "renumbered article XVI, section 16",
        "The substance of what is now article V, section 13 was originally added to the state "
        "Constitution as article V, section 21.",
        "(substantially incorporated in the California Constitution as article I, section 19)",
        # Invented.
        "under the former California Constitution at article XI, section 8",
        "provisions of the former California Constitution (e.g., art. XI, § 6; art. XI, § 8)",
    ],
)
def test_where_a_provision_once_stood_is_not_indexed(text: str) -> None:
    assert articles(text) == set()


@pytest.mark.parametrize(
    "text,expected",
    [
        # Invented. "Former" before the Constitution's name covers its whole list.
        ("(Former Cal. Const., art. XI, § 6; art. XI, § 8.)", set()),
        ("(Former Cal. Const., art. XI, §§ 6, 7 and art. XI, § 8.)", set()),
        ("(Former California Constitution, article XI, section 6 and article XI, section 8.)",
         set()),
        # Until a "now".
        ("(Former Cal. Const., art. I, § 13, now art. I, § 16.)", {"I-16"}),
        ("(Former Cal. Const., art. XI, § 6; art. XI, § 8 (now art. XI, § 5).)", {"XI-5"}),
        # Before one member, it covers that member.
        ("(Cal. Const., art. XI, § 5; former art. XI, § 6; art. XI, § 8.)", {"XI-5", "XI-8"}),
        # Before another list, it does not reach this one.
        ("(Former Cal. Const., art. I, § 13; Cal. Const., art. XI, § 5; art. XI, § 8.)",
         {"XI-5", "XI-8"}),
    ],
)
def test_former_before_the_constitutions_name_covers_its_list(
    text: str, expected: set[str]
) -> None:
    assert articles(text) == expected


@pytest.mark.parametrize(
    "name",
    ["Formerly Cal. Const.", "then Cal. Const.", "prior Cal. Const.", "Old Cal. Const.",
     "the original California Constitution", "the 1879 California Constitution"],
)
def test_other_words_for_a_former_constitution_cover_its_list(name: str) -> None:
    assert "XI-8" not in articles(f"({name}, art. XI, § 6; art. XI, § 8.)")


@pytest.mark.parametrize(
    "old",
    ["§ 21, now § 3", "§ 21 (now art. XVI, § 3)", "§ 21 [now § 3]", "§§ 21-25, now § 3",
     "§§ 21, 25, now § 3", "§ 21, subd. (a), now § 3", "§ 21(a), now § 3", "§ 21, currently § 3",
     "§ 21, later art. XVI, § 3", "§ 21 (since repealed)", "§ 21 (repealed in 1974)",
     "§ 21, renumbered in 1974 as art. XVI, § 3", "§ 21, as amended and renumbered in 1974",
     "§ 21 (superseded in 1974)", "§ 21, which became art. XVI, § 3", "§ 21, before 1974",
     "§ 21 (until 1974)", "§ 21, then in effect", "§ 21, as it read in 1960",
     "§ 21, as it then stood"],
)
def test_words_that_make_the_number_before_them_an_old_one(old: str) -> None:
    assert "XIII-21" not in articles(f"(Cal. Const., art. XI, § 5; art. XIII, {old}.)")


@pytest.mark.parametrize(
    "text,expected",
    [
        # Another document, named before the article or after it.
        ("(Cal. Const., art. XI, § 5; Bylaws, art. III, § 1.)", {"XI-5"}),
        ("(Cal. Const., art. XI, § 5; Rivermont City Charter, art. XV, § 1500.)", {"XI-5"}),
        ("(Cal. Const., art. XI, § 5; art. XV, § 1500 of the Rivermont City Charter.)", {"XI-5"}),
        ("(Cal. Const., art. XI, § 5; art. XV of Rivermont's charter.)", {"XI-5"}),
        ("(Cal. Const., art. XI, § 5; art. XV, § 1500, Rivermont City Charter.)", {"XI-5"}),
        ("(Cal. Const., art. XI, § 5; art. III, § 4, Bylaws.)", {"XI-5"}),
        ("(Cal. Const., art. XI, § 5; art. II, ch. 8, Mun. Code.)", {"XI-5"}),
        ("(Cal. Const., art. XI, § 5; art. XV, §§ 1500-1510 of the Rivermont City Charter.)",
         {"XI-5"}),
        ("(Cal. Const., art. XI, § 5; art. XV, §§ 1500.1 to 1500.4 of the Rivermont City "
         "Charter.)", {"XI-5"}),
        ("(Cal. Const., art. XI, § 5; art. XV, § 1500 et seq., Rivermont City Charter.)",
         {"XI-5"}),
        ("(Cal. Const., art. XI, § 5; art. XV, § 1500a of the Rivermont City Charter.)",
         {"XI-5"}),
        ("(Cal. Const., art. XI, § 5; art. XV, § 1500, subds. (a)-(c), of the Rivermont City "
         "Charter.)", {"XI-5"}),
        ("(Cal. Const., art. XI, § 5; art. XV, § 1500 [Rivermont City Charter].)", {"XI-5"}),
        ("(Cal. Const., art. XI, § 5; art. XV, § 1500, Rivermont City and County Charter.)",
         {"XI-5"}),
        ("(Cal. Const., art. XI, § 5; art. XV, § 1500 (city charter).)", {"XI-5"}),
        ("(Cal. Const., art. XI, § 5; art. III, § 4 [the lodge's bylaws].)", {"XI-5"}),
        # A code or a case ends the list.
        ("(Cal. Const., art. XI, § 5; Gov. Code, § 34450; art. III, § 4.)", {"XI-5"}),
        ("(Cal. Const., art. XI, § 5; Smith v. Jones (1969) 1 Cal.3d 56; art. III, § 4.)",
         {"XI-5"}),
        # The federal Constitution, or another state's.
        ("(Cal. Const., art. I, § 7; U.S. Const., art. I, § 9; art. I, § 10.)", {"I-7"}),
        ("(U.S. Const., art. I, § 9; art. I, § 10; Cal. Const., art. I, § 7.)", {"I-7"}),
        ("(Cal. Const., art. I, § 7; art. I, § 10, cl. 1, U.S. Const.)", {"I-7"}),
        ("(Cal. Const., art. I, § 7; art. I, § 10, federal Constitution.)", {"I-7"}),
        ("(Cal. Const., art. I, § 7; art. X, § 1, Nevada Constitution.)", {"I-7"}),
        ("(Cal. Const., art. I, § 7; art. I, § 10 (U.S.).)", {"I-7"}),
        ("(Cal. Const., art. VI, § 10; art. III, § 2 (the federal case-or-controversy clause).)",
         {"VI-10"}),
        ("Compare Cal. Const., art. VI, § 10 and article III, section 2, which limits what a "
         "federal court may hear.", {"VI-10"}),
        # A clause number is the federal Constitution's form.
        ("(Cal. Const., art. I, § 9; art. I, § 10, cl. 1.)", {"I-9"}),
        # A description that names another source.
        ("(Cal. Const., art. XI, § 5, City Charter; art. III, § 4.)", {"XI-5"}),
        ("(Cal. Const., art. I, § 7 (equal protection under the federal clause); "
         "art. I, § 10.)", {"I-7"}),
        # The end of the sentence, or of the parenthetical.
        ("(Cal. Const., art. XI, § 5.) The board met under article III, section 2.", {"XI-5"}),
        ("The city may act (Cal. Const., art. XI, § 5), and see article III, section 4.",
         {"XI-5"}),
        # "Id." is never kept, though here it can only be California's.
        ("See Cal. Const., art. XIII, §§ 17-19, 28; id., art. XX, § 22; compare",
         {"XIII-17", "XIII-28"}),
        # "Const." alone may be an association's own.
        ("(Const., art. II, § 1; art. III, § 4.)", {"II-1"}),
        # An old number.
        ("(Cal. Const., art. XIII, § 8, formerly art. XXVIII.)", {"XIII-8"}),
        ("(Cal. Const., art. XI, § 5; art. XIII, § 42, now art. XVI, § 17.)", {"XI-5", "XVI-17"}),
        # No section number: "article III" opens the sentence's own clause.
        ("In contrast to Cal. Const., art. VI, § 10, article III confines the federal courts to "
         "cases and controversies.", {"VI-10"}),
        ("Standing differs under Cal. Const., art. VI, § 10 and article III.", {"VI-10"}),
        ("It rests on Cal. Const., art. VI, § 10 and, second, on article III.", {"VI-10"}),
        ("It rests on Cal. Const., art. VI, § 10 and article III, second clause.", {"VI-10"}),
        # Spelled out after a comma or a semicolon, it may do so even with one.
        ("In contrast to Cal. Const., art. VI, § 10, article III, section 2, as the courts read "
         "it, requires an injury.", {"VI-10"}),
        ("The state rule is in Cal. Const., art. VI, § 10; article III, section 2, as the courts "
         "read it, requires an injury.", {"VI-10"}),
    ],
)
def test_a_list_stops_where_californias_name_does(text: str, expected: set[str]) -> None:
    assert articles(text) == expected


@pytest.mark.parametrize("article", ["article III, section 2", "art. III, § 2, subd. (a)"])
@pytest.mark.parametrize("verb", ["limits", "is", "required", "may reach", "cannot go"])
def test_an_article_with_a_verb_of_its_own_is_not_in_the_list(article: str, verb: str) -> None:
    text = f"California looks to Cal. Const., art. VI, § 10, and {article} {verb} no further."
    assert articles(text) == {"VI-10"}


@pytest.mark.parametrize(
    "words", ["prohibit it", "to regulate", "in municipal affairs", "as amended", "which bar it"]
)
def test_words_that_may_follow_a_list(words: str) -> None:
    text = f"the power given by Cal. Const., art. XI, § 5 and article XI, section 7 {words}"
    assert articles(text) == {"XI-5", "XI-7"}


@pytest.mark.parametrize(
    "text",
    [
        "The California Constitution has no case-or-controversy requirement like that of "
        "article III.",
        "The California Constitution has no case-or-controversy requirement like that of "
        "article III, section 2.",
        "The California Constitution, unlike article III, section 2, does not",
        # "As" with no verb that puts the provision there.
        "Standing is not limited in the California Constitution as article III, section 2 "
        "limits it in federal court.",
        "No such clause appears in the California Constitution, as article III, section 2 does.",
        # The subject of "is found in" may be anyone's provision.
        "The federal counterpart to this clause of the California Constitution is found in "
        "article I, section 10.",
        "The case-or-controversy requirement missing from the California Constitution is found "
        "in article III, section 2.",
        # "The state Constitution" may be another state's.
        "In Florida, by contrast, the state Constitution provides in article I, section 23 for a "
        "right of privacy.",
        "Florida recognizes a right of privacy. The state Constitution provides in article I, "
        "section 23 that",
        "the contract clauses of the state (art. I, § 9) and federal (art. I, § 10) constitutions",
        "the federal and state Constitutions provide in article I, section 10",
        "the Washington State Constitution provides in article I, section 7",
        "the California Constitution provides in article III of the charter, section 4",
        # No section number: too little to go on.
        "the California Constitution provides in article II that",
        # An unqualified name, further off than the words rule 1 allows.
        "the Constitution provides in article II, section 10",
    ],
)
def test_californias_name_nearby_is_not_enough(text: str) -> None:
    assert articles(text) == set()


@pytest.mark.parametrize(
    "text,expected",
    [
        # Named right beside the article; the code after it is a second source.
        ("the provisions of section 9(g), article IX of the California Constitution and "
         "Education Code section 92030", {"IX"}),
        ("in conflict with article VII of the Constitution and Government Code section 18598.",
         {"VII"}),
        ("the terms of article XVI of the Constitution. The bond act received the requisite "
         "electorate approval", {"XVI"}),
        ("the directive of article VII of the Constitution is Government Code section 3000",
         {"VII"}),
        # Invented: an association's own, another state's, a foreign one, and a
        # former article.
        ("article III of the association's constitution and by-laws", set()),
        ("article III of the Constitution and By-Laws", set()),
        ("article III of the Constitution and Rules of the union", set()),
        ("article V of the Constitution and Standing Rules of the Association", set()),
        ("article V of the Constitution and Code of Ethics of the Association", set()),
        ("article V of the Constitution or Code of Ethics", set()),
        ("article III of the Association's Constitution and Government Code section 3543.1",
         set()),
        ("article V of its constitution and the City Charter", set()),
        ("article X of the Nevada Constitution and Government Code section 1090", set()),
        ("article VI of the Constitution Act, 1867", set()),
        ("former article XX, section 11 of the California Constitution and Government Code "
         "section 1021", set()),
    ],
)
def test_a_code_after_the_constitution_does_not_take_the_article(
    text: str, expected: set[str]
) -> None:
    assert articles(text) == expected


def test_a_footnote_number_is_not_part_of_a_constitution_section() -> None:
    """Section 6 and footnote 1. The article is certain; "6.1" would be wrong."""
    text = "under California Constitution, article VI, section 6.1 Specifically, we are asked"
    assert articles(text) == {"VI"}


# --- a footnote number printed against a section number (2026-11-14) ----------
# Text taken from a court's PDF has lost the superscript, so a footnote number
# runs into the section number before it: "section 1382.[fn 2] Petitioners"
# reads "section 1382.2 Petitioners". Every sentence is invented, in the forms
# that occur.


@pytest.mark.parametrize(
    "text,expected",
    [
        ("Penal Code section 1382.2 Petitioners contend the delay was improper.", set()),
        ("Business and Professions Code section 17200.2 The plaintiffs sued.", set()),
        ("Evidence Code section 1040.8 After some discussion, the court ruled.", set()),
        # A list member of one or two digits; the members before it stay.
        ("(Pen. Code, §§ 459, 1 Because the plea was entered, we do not reach it.)",
         {("PEN", "459")}),
        ("Insurance Code section 11580, 2 Smith v. Jones held otherwise.", {("INS", "11580")}),
        ("(Gov. Code, § 12940,1 Smith v. Jones (1990) 1 Cal.3d 1.)", {("GOV", "12940")}),
        ("Penal Code sections 1170.1 and 1385.1 The court struck the term.",
         {("PEN", "1170.1")}),
    ],
)
def test_a_footnote_number_is_not_part_of_the_section(text: str, expected: set) -> None:
    assert codes(text) == expected


@pytest.mark.parametrize(
    "text,expected",
    [
        # A period between the number and the next sentence: no footnote shape.
        ("The court applied Penal Code section 1170.1. The sentence stands.",
         {("PEN", "1170.1")}),
        # Two digits after the period: real sections are numbered this way.
        ("Penal Code section 1170.12 Defendant contends otherwise.", {("PEN", "1170.12")}),
        # Not followed by a capitalized word.
        ("Penal Code section 1382.2 applies here.", {("PEN", "1382.2")}),
        ("Penal Code section 1382.2, subdivision (a), applies.", {("PEN", "1382.2")}),
        # A whole number after a singular marker is not a list member.
        ("Penal Code section 1382 Petitioners contend otherwise.", {("PEN", "1382")}),
        ("(Pen. Code, §§ 459, 460.)", {("PEN", "459"), ("PEN", "460")}),
        ("Penal Code sections 12 and 13 apply.", {("PEN", "12"), ("PEN", "13")}),
    ],
)
def test_forms_near_the_footnote_shape_are_unchanged(text: str, expected: set) -> None:
    assert codes(text) == expected


@pytest.mark.parametrize(
    "text,expected",
    [
        # From published opinions and letters. The note is written out, so the
        # last digit is the section's own.
        ("Labor Code section 6404.5 Footnote No. 1 prohibits smoking in most places of employment",
         {("LAB", "6404.5")}),
        ("Code of Civil Procedure section 170.9 Footnote No. 1 provides:", {("CCP", "170.9")}),
        # A capitalized section, and its own subdivision.
        ("Government Code Section 3543.1 Subdivision (b) provides in part that employee "
         "organizations", {("GOV", "3543.1")}),
        # Not those shapes: "Subdivision" opens the next sentence, or the note is
        # one the sentence is about.
        ("Penal Code section 7.4 Subdivision (a) of section 2 contains the limit.", set()),
        ("Penal Code Section 1099.1 Subdivision (a) of section 1099 contains the limit.", set()),
        ("Penal Code section 1099.1 Subdivision (a) contains the limit.", set()),
        ("Penal Code section 1382.2 Footnote 3 of the opinion says so.", set()),
    ],
)
def test_words_that_rule_out_a_footnote_number(text: str, expected: set) -> None:
    assert codes(text) == expected


def test_a_one_digit_decimal_section_before_a_capitalized_word_is_lost() -> None:
    """The cost of the rule: a real section in a heading looks the same."""
    assert codes("Civil Code Section 1942.1 In one sentence the statute says so.") == set()


# --- a page marker inside "United States" (2026-11-14) -------------------------
# CourtListener marks reporter pages inline ("*764"), and a page can turn in the
# middle of a name. Every sentence is invented.


@pytest.mark.parametrize(
    "text",
    [
        "The tax was void under section 1 of article XIV of the constitution of the "
        "United *764 States.",
        "The clause in article VI of the United **512 States Constitution controls.",
    ],
)
def test_a_page_marker_inside_united_states_is_still_federal(text: str) -> None:
    assert extract(text) == []


# --- a capitalized "Article" (2026-12-30) --------------------------------------
#
# The wording follows published Attorney General opinions, shortened.


@pytest.mark.parametrize(
    "text,expected",
    [
        ("State agencies provided for in Article IV of the California Constitution whose "
         "meetings are open", {"IV"}),
        ("Article VII of the Constitution includes within the state civil service", {"VII"}),
        ("The amendment was designated as Article XXIV of the California Constitution.",
         {"XXIV"}),
        ("(Cal. Const., Art. XI, § 7.)", {"XI-7"}),
        ("California Constitution, Article XI, Section 7", {"XI-7"}),
        ("Article XIII A was adopted in 1978", {"XIII A"}),
        ("Article XI, Section 7 of the STATE Constitution", {"XI-7"}),
        ("Article XI of the Constitution of the State of California", {"XI"}),
    ],
)
def test_a_capitalized_article_is_read_like_any_other(text: str, expected: set[str]) -> None:
    assert articles(text) == expected


@pytest.mark.parametrize(
    "text",
    [
        "Article VI, clause 2 of the United States Constitution provides",
        "(U.S. Const., Art. I, § 8, cl. 3.)",
        "Article VII of the Rivermont City Charter authorizes the combining of offices",
        "Article II, Section 3 of the lease",
        "warehouses pursuant to Article X of the Nevada Constitution and Section 361.160",
        "article X, section 2 of the Constitution of the State of Nevada",
        "the Nevada Constitution, article X, section 2, provides",
        "the pension fund established by Article XX of the SEIU Constitution",
        "Article XI, section 5 provides",
        "as prescribed by this Article. If after readvertising",
        "Under this Article. It is not the intent",
    ],
)
def test_an_article_of_something_else_is_not_californias(text: str) -> None:
    assert articles(text) == set()


def test_a_capitalized_article_can_open_its_own_clause() -> None:
    text = "In contrast to Cal. Const., art. VI, § 10, Article III, section 2, by its terms"
    assert articles(text) == {"VI-10"}


@pytest.mark.parametrize(
    "text",
    [
        "article X, section 2 of the Nevada Constitution",
        "section 2 of article X of the Nevada Constitution",
        "article X, section 2 of the Constitution of the State of Nevada",
        "section 2 of article X of the Constitution of Nevada",
        "the Nevada Constitution, article X, section 2",
        "Article XX, section 2 of the SEIU Constitution",
    ],
)
def test_scan_leaves_out_anothers_constitution(text: str) -> None:
    """Even in a document that has already cited California's."""
    assert scan(text) == []
    both = scan("Cal. Const., art. XI, § 7, is like " + text)
    assert [(c.article, c.section_num) for c in both] == [("XI", "7")]
