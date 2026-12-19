"""California case citations (ca_citations.cases).

Every string below is real: examples printed in the California Style Manual
(4th ed. 2000), §§ 1:13-1:14, text from California Supreme Court opinions and
orders as CourtListener serves them, the comment to Cal. Rules of Court, rule
8.1115, and citations as CourtListener's own records write them.
"""

from __future__ import annotations

import pytest

from ca_citations import case_cites


def cites(text: str) -> list[str]:
    return [c.cite for c in case_cites(text)]


# --- the Style Manual's own examples ------------------------------------------------

@pytest.mark.parametrize("text, expected", [
    ("Waller v. Truck Ins. Exchange Co. (1995) 11 Cal.4th 1 [44 Cal.Rptr.2d 370, "
     "900 P.2d 619]", ["11 Cal.4th 1", "44 Cal.Rptr.2d 370", "900 P.2d 619"]),
    ("Gray v. Zurich Insurance Co. (1966) 65 Cal.2d 263 [54 Cal.Rptr. 104,416\nP.2d 801]",
     ["65 Cal.2d 263", "54 Cal.Rptr. 104", "416 P.2d 801"]),  # the PDF drops a space
    ("People v. Noab (1971) 5 Cal.3d 469", ["5 Cal.3d 469"]),
    ("Arnold v. Hopkins (1928) 203 Cal. 553", ["203 Cal. 553"]),
    ("People v. Barbera (1926) 78 Cal.App. 277", ["78 Cal.App. 277"]),
    ("Carlisle v. Kanaywer (1972) 24 Cal.App.3d 587", ["24 Cal.App.3d 587"]),
    ("Board of Supervisors v. Superior Court (1989) 207 Cal.App.3d 552, 557\n[254 Cal.Rptr. 905]",
     ["207 Cal.App.3d 552", "254 Cal.Rptr. 905"]),
    ("Dynamic Ind. Co. v. City of Long Beach (1958) 159 Cal.App.2d 294,\n298-299 [323 P.2d 768]",
     ["159 Cal.App.2d 294", "323 P.2d 768"]),
])
def test_style_manual_examples(text: str, expected: list[str]) -> None:
    assert cites(text) == expected


# --- the fifth series ----------------------------------------------------------------

def test_the_fifth_series_of_both_official_reporters() -> None:
    """From In re J.L. (Mar. 11, 2026, S295088) and People v. Barrera (2026)."""
    jl = ("which appears at 117 Cal.App.5th 388, 340 Cal.Rptr.3d 306. (Cal. Const., art. VI, "
          "§ 14; Cal. Rules of Court, rule 8.1125(c)(2).)")
    assert cites(jl) == ["117 Cal.App.5th 388", "340 Cal.Rptr.3d 306"]
    (powell,) = case_cites("People v. Powell (2018) 5 Cal.5th 921, 944")
    assert (powell.cite, powell.pinpoint, powell.official, powell.court) == (
        "5 Cal.5th 921", "944", True, "supreme")
    (app,) = case_cites(jl)[:1]
    assert (app.official, app.court) == (True, "appeal")


@pytest.mark.parametrize("text, expected", [
    # Sunflower Alliance v. Dept. of Conservation (2026), as CourtListener serves it.
    ("Los Angeles Unified School Dist. v. Superior Court (2023) 14 Cal.5th 758, 767, 768, "
     "308 Cal. Rptr.3d 822", ["14 Cal.5th 758", "308 Cal.Rptr.3d 822"]),
    # CourtListener's own records.
    ("345 Cal. Rptr. 3d 631", ["345 Cal.Rptr.3d 631"]),
    ("591 P.3d 829", ["591 P.3d 829"]),
    ("35 Cal. App. 5th 531", ["35 Cal.App.5th 531"]),
    ("15 Cal. 5th 433", ["15 Cal.5th 433"]),
])
def test_spacing_is_not_significant(text: str, expected: list[str]) -> None:
    assert cites(text) == expected


def test_a_pinpoint_is_kept_but_a_following_volume_is_not_a_pinpoint() -> None:
    first, second = case_cites("which appears at 35 Cal.App.5th 531, 247 Cal.Rptr.3d 496.")
    assert first.pinpoint is None and second.cite == "247 Cal.Rptr.3d 496"
    (hayden,) = case_cites("In re Marriage of Hayden (1981) 124 Cal.App.3d 72, 77, fn. 1")
    assert (hayden.cite, hayden.pinpoint) == ("124 Cal.App.3d 72", "77")
    (union,) = case_cites("(2019) 7 Cal.5th 1171, 1184\u20131185")
    assert union.pinpoint == "1184\u20131185"


def test_auto_equity_from_the_rule_comment() -> None:
    (c,) = case_cites("(See Auto Equity Sales, Inc. v. Superior Court (1962) 57 Cal.2d\n450, 456 "
                      "(Auto Equity) [")
    assert (c.cite, c.pinpoint, c.raw) == ("57 Cal.2d 450", "456", "57 Cal.2d\n450")


# --- the appellate division supplements ----------------------------------------------

@pytest.mark.parametrize("text, reporter", [
    ("Crisales v. Estrada, 204 Cal. App. Supp. 4th 1", "Cal.App.4th Supp."),  # CourtListener
    ("204 Cal.App.4th Supp. 1", "Cal.App.4th Supp."),                         # Style Manual order
    ("10 Cal.App.Supp. 1", "Cal.App.Supp."),
])
def test_supplements(text: str, reporter: str) -> None:
    (c,) = case_cites(text)
    assert (c.reporter, c.court, c.official) == (reporter, "appellate_division", True)


# --- what is not a case citation -----------------------------------------------------

@pytest.mark.parametrize("text", [
    "( Cal. Const., art. VI, section 14 ; Cal. Rules of Court, rule 8.1125(c)(1).)",
    "S.B. 620 (Stats. 2017, ch. 682)",
    "Froyd v. Cook (E.D.Cal. 1988) 681 F.Supp. 669, 672, fn. 9",
    "Powell, supra, 5 Cal.5th at p. 944",          # a short form needs context
    "See Gov. Code, § 54953.",
    "Ellingburg v. United States (2026) 607 U.S. 163",
    "the 3d district",
])
def test_not_a_california_case_citation(text: str) -> None:
    assert case_cites(text) == []


def test_unofficial_reporters_name_no_court() -> None:
    rptr, pac = case_cites("44 Cal.Rptr.2d 370, 900 P.2d 619")
    assert (rptr.official, rptr.court, pac.official, pac.court) == (False, None, False, None)


def test_offsets_point_at_the_citation() -> None:
    text = "Molina v. Superior Court (2019) 35 Cal.App.5th 531, 540."
    (c,) = case_cites(text)
    assert text[c.start:c.end] == "35 Cal.App.5th 531" == c.raw
