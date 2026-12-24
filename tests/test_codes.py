"""Every California code, in every form a California writer uses, resolves.

Before the 2026-10-30 fix, 22 common forms failed: six of the 29 CSM
abbreviations (including "Pub. Resources Code", the CEQA code), "Code of Civil
Procedure", and every long form written with "&". The lookup was an exact match
on keys that disagreed with the normalizer about "&", "and", and "of".
"""

from __future__ import annotations

import pytest

from ca_citations.codes import ambiguous_codes, resolve_code, shorthand_kind
from ca_citations.extract import extract
from ca_citations.parser import CitationParseError, parse
from ca_citations.scanner import scan

# (law_code, official long name, California Style Manual 4th ed. abbreviation)
ALL_CODES: list[tuple[str, str, str]] = [
    ("BPC", "Business and Professions Code", "Bus. & Prof. Code"),
    ("CIV", "Civil Code", "Civ. Code"),
    ("CCP", "Code of Civil Procedure", "Code Civ. Proc."),
    ("COM", "Commercial Code", "Com. Code"),
    ("CORP", "Corporations Code", "Corp. Code"),
    ("EDC", "Education Code", "Ed. Code"),
    ("ELEC", "Elections Code", "Elec. Code"),
    ("EVID", "Evidence Code", "Evid. Code"),
    ("FAM", "Family Code", "Fam. Code"),
    ("FIN", "Financial Code", "Fin. Code"),
    ("FGC", "Fish and Game Code", "Fish & G. Code"),
    ("FAC", "Food and Agricultural Code", "Food & Agr. Code"),
    ("GOV", "Government Code", "Gov. Code"),
    ("HNC", "Harbors and Navigation Code", "Harb. & Nav. Code"),
    ("HSC", "Health and Safety Code", "Health & Saf. Code"),
    ("INS", "Insurance Code", "Ins. Code"),
    ("LAB", "Labor Code", "Lab. Code"),
    ("MVC", "Military and Veterans Code", "Mil. & Vet. Code"),
    ("PEN", "Penal Code", "Pen. Code"),
    ("PROB", "Probate Code", "Prob. Code"),
    ("PCC", "Public Contract Code", "Pub. Contract Code"),
    ("PRC", "Public Resources Code", "Pub. Resources Code"),
    ("PUC", "Public Utilities Code", "Pub. Util. Code"),
    ("RTC", "Revenue and Taxation Code", "Rev. & Tax. Code"),
    ("SHC", "Streets and Highways Code", "Sts. & Hy. Code"),
    ("UIC", "Unemployment Insurance Code", "Unemp. Ins. Code"),
    ("VEH", "Vehicle Code", "Veh. Code"),
    ("WAT", "Water Code", "Wat. Code"),
    ("WIC", "Welfare and Institutions Code", "Welf. & Inst. Code"),
]


def _forms(long_name: str, csm: str) -> list[str]:
    """CSM abbreviation, long name, and the long name / CSM with '&' and 'and'
    swapped — writers use both."""
    forms = [csm, long_name]
    forms.append(long_name.replace(" and ", " & "))
    forms.append(csm.replace(" & ", " and "))
    return list(dict.fromkeys(forms))


CASES = [
    pytest.param(law_code, form, id=f"{law_code}:{form}")
    for law_code, long_name, csm in ALL_CODES
    for form in _forms(long_name, csm)
]


def test_table_covers_all_29_codes() -> None:
    assert len(ALL_CODES) == 29
    assert len({c for c, _, _ in ALL_CODES}) == 29


@pytest.mark.parametrize(("law_code", "form"), CASES)
def test_code_name_resolves(law_code: str, form: str) -> None:
    entry = resolve_code(form)
    assert entry is not None, form
    assert entry.law_code == law_code


@pytest.mark.parametrize(("law_code", "form"), CASES)
def test_parser_section_form(law_code: str, form: str) -> None:
    parsed = parse(f"{form} section 100")
    assert (parsed.law_code, parsed.section_num) == (law_code, "100")


@pytest.mark.parametrize(("law_code", "form"), CASES)
def test_scanner_in_prose(law_code: str, form: str) -> None:
    results = scan(f"The court relied on {form} section 100 in reaching that result.")
    assert [(r.law_code, r.section_num) for r in results] == [(law_code, "100")]


@pytest.mark.parametrize(("law_code", "form"), CASES)
def test_scanner_csm_parenthetical(law_code: str, form: str) -> None:
    results = scan(f"The agency must act. ({form}, § 100, subd. (b).)")
    assert len(results) == 1
    cite = results[0]
    assert (cite.law_code, cite.section_num, cite.subsection_path) == (
        law_code,
        "100",
        ["b"],
    )
    assert cite.confidence == "high"


@pytest.mark.parametrize(
    ("form", "law_code"),
    [
        # Bluebook forms
        ("Cal. Pub. Res. Code", "PRC"),
        ("Cal. Sts. & High. Code", "SHC"),
        ("Cal. Gov't Code", "GOV"),
        ("Cal. Health & Safety Code", "HSC"),
        ("Cal. Food & Agric. Code", "FAC"),
        # Variants found in the 2026-10-30 review
        ("Pub. Utilities Code", "PUC"),
        ("Pub. Utils. Code", "PUC"),
        ("Pub. Resource Code", "PRC"),
        ("Food and Agriculture Code", "FAC"),
        ("Harb. and Nav. Code", "HNC"),
        ("Welf. and Inst. Code", "WIC"),
    ],
)
def test_other_common_forms(form: str, law_code: str) -> None:
    entry = resolve_code(form)
    assert entry is not None and entry.law_code == law_code


@pytest.mark.parametrize("raw", ["Civil Code and", "and Penal Code", "Civil and"])
def test_leading_or_trailing_and_does_not_resolve(raw: str) -> None:
    """Only an interior 'and' is a conjunction inside a code name. A dangling
    one means the run crossed into the surrounding sentence."""
    assert resolve_code(raw) is None


# --- lawyers' shorthand -------------------------------------------------------

# (form, law_code, confidence)
ACRONYMS = [
    ("GC", "GOV", "medium"),
    ("BP", "BPC", "medium"),
    ("FC", "FAM", "medium"),
    ("IC", "INS", "medium"),
    ("LC", "LAB", "medium"),
    ("B&P", "BPC", "high"),
    ("H&S", "HSC", "high"),
    ("R&T", "RTC", "high"),
    ("S&H", "SHC", "high"),
    ("W&I", "WIC", "high"),
]
SHORT_NAMES = [
    ("Corps", "CORP"),
    ("Fish & Game", "FGC"),
    ("Food & Ag", "FAC"),
    ("Harb. & Nav.", "HNC"),
    ("Mil. & Vet.", "MVC"),
    ("Sts. & Hy.", "SHC"),
    ("Unemp.", "UIC"),
]


@pytest.mark.parametrize(("form", "law_code", "confidence"), ACRONYMS)
def test_acronym_resolves_where_someone_names_a_code(
    form: str, law_code: str, confidence: str
) -> None:
    for raw in (form, form.lower(), f"Cal. {form}"):
        entry = resolve_code(raw)
        assert entry is not None and (entry.law_code, entry.confidence) == (law_code, confidence)
    parsed = parse(f"{form.lower()} § 100(a)")
    assert (parsed.law_code, parsed.section_num) == (law_code, "100")
    # A two-letter form resolves, and says that it was read from an acronym.
    assert bool(parsed.warnings) == (confidence == "medium")


@pytest.mark.parametrize(("form", "law_code"), SHORT_NAMES)
def test_short_name_resolves_where_someone_names_a_code(form: str, law_code: str) -> None:
    assert shorthand_kind(form) == "short name"
    assert parse(f"{form} § 100").law_code == law_code


def test_acronym_without_a_section_marker() -> None:
    parsed = parse("GC 54950")
    assert (parsed.law_code, parsed.section_num) == ("GOV", "54950")


@pytest.mark.parametrize(
    ("form", "law_code"),
    [
        ("B&P Code", "BPC"),
        ("H&S Code", "HSC"),
        ("R&T Code", "RTC"),
        ("S&H Code", "SHC"),
        ("W&I Code", "WIC"),
        ("Food & Ag Code", "FAC"),
        ("Cal. U. Com. Code", "COM"),
        ("U. Com. Code", "COM"),
    ],
)
def test_shorthand_with_the_word_code_is_an_ordinary_name(form: str, law_code: str) -> None:
    assert shorthand_kind(form) is None
    assert parse(f"{form} § 100").law_code == law_code
    text = f"The complaint also alleges a violation of section 100 of the {form}."
    assert [(c.law_code, c.section_num) for c in scan(text)] == [(law_code, "100")]


@pytest.mark.parametrize(("form", "law_code", "confidence"), ACRONYMS)
def test_acronym_counts_in_prose_beside_a_section(
    form: str, law_code: str, confidence: str
) -> None:
    for text in (
        f"The notice did not comply with {form} § 100.",
        f"The notice was defective. ({form}, § 100.)",
        f"{form} section 100 governs the notice.",
    ):
        cites = scan(text)
        assert [(c.law_code, c.section_num, c.attribution) for c in cites] == [
            (law_code, "100", "named")
        ]
        assert cites[0].confidence == confidence


def test_acronym_with_a_list_and_with_spaces() -> None:
    assert [(c.law_code, c.section_num) for c in scan("See GC §§ 54950, 54953, and 54954.")] == [
        ("GOV", "54950"), ("GOV", "54953"), ("GOV", "54954"),
    ]
    assert [(c.law_code, c.section_num) for c in scan("Under B & P § 17200, a business")] == [
        ("BPC", "17200")
    ]


@pytest.mark.parametrize(
    "text",
    [
        # the acronym is a person or a thing
        "Owner shall pay the GC, section 5 notwithstanding.",
        "Notice goes to our GC. Section 5 sets the deadline.",
        "The city paid GC. Section 5 sets the deadline.",
        "A draw under Section 5 of the LC is due in ten days.",
        "Section 4 of the GC agreement controls.",
        # lowercase letters are not an acronym
        "The ic section 5 of the board was replaced.",
        # a short name without "Code" names an agency as often as a code
        "The Department of Fish & Game, section 5 of the permit, agreed.",
        "Section 5 of the Fish and Game Commission policy applies.",
        "The Corps, section 5 of the permit, agreed.",
        "DEPARTMENT OF FISH & GAME, SECTION 5",
    ],
)
def test_shorthand_is_not_a_code_elsewhere_in_prose(text: str) -> None:
    assert scan(text) == []
    assert extract(text) == []


@pytest.mark.parametrize("raw", ["EC § 1040", "ec section 1040", "EC 1040"])
def test_ec_is_reported_as_ambiguous(raw: str) -> None:
    assert resolve_code("EC") is None
    assert [c.law_code for c in ambiguous_codes("ec")] == ["EVID", "EDC"]
    with pytest.raises(CitationParseError, match=r"Evidence Code \(EVID\) or Education Code"):
        parse(raw)


@pytest.mark.parametrize("tail", ["EC § 1040", "(EC, § 1040.)", "EC §§ 1040, 1041"])
def test_ec_in_prose_never_takes_a_nearby_code(tail: str) -> None:
    """It used to be carried forward to the last code named: Gov. Code, § 1040."""
    cites = scan(f"The agency relied on Gov. Code, § 54950 and also {tail}")
    assert [(c.law_code, c.section_num) for c in cites] == [("GOV", "54950")]


def test_ec_beside_a_named_code_is_read_from_the_name() -> None:
    cites = scan("EC section 1040 of the Evidence Code protects the record.")
    assert [(c.law_code, c.section_num) for c in cites] == [("EVID", "1040")]


def test_another_states_uniform_commercial_code_is_not_californias() -> None:
    assert scan("Tex. U. Com. Code, § 2207") == []
