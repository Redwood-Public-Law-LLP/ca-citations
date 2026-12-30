"""`include_bare_articles`: "article XI, section 5" in a document that names the
California Constitution elsewhere. The passages follow the wording of published
Attorney General opinions, shortened.
"""

from __future__ import annotations

import pytest

from ca_citations import extract

NAMED = "(Cal. Const., art. I, § 7.) "
FILLER = "The question has been considered in several earlier opinions of this office. " * 6


def _inferred(text: str, *more: str) -> list[str]:
    cites = extract(text, *more, include_bare_articles=True)
    return [c.section for c in cites if c.form == "constitution-inferred"]


@pytest.mark.parametrize(
    "text,key",
    [
        ('Further, article III, section 3, provides that "[t]he powers', "III-3"),
        ("does not violate article XI, section 10(a).", "XI-10"),
        ("Article XVI, section 5 in turn provides:", "XVI-5"),
        ("Section 4 of article VII provides: ", "VII-4"),
        ("Subdivision (a) of section 10 of article XI additionally states", "XI-10"),
        ("Similarly, section 3 (g) of article XIII, which exempts", "XIII-3"),
        ("contract clauses of the state (art. I, § 9) and federal", "I-9"),
        ('to "subordinate judicial duties" (art. VI, § 22).', "VI-22"),
    ],
)
def test_a_bare_article_is_kept_and_labeled_when_asked_for(text: str, key: str) -> None:
    document = NAMED + FILLER + text
    assert _inferred(document) == [key]
    assert key not in [c.section for c in extract(document)]


def test_off_by_default_changes_nothing() -> None:
    document = NAMED + FILLER + "Section 4 of article VII provides"
    assert extract(document) == extract(document, include_bare_articles=False)
    assert all(c.inferred_depth == 0 for c in extract(document))


@pytest.mark.parametrize(
    "document",
    [
        FILLER + "article XI, section 5 provides",
        "(U.S. Const., art. I, § 10.) " + FILLER + "article XI, section 5 provides",
        "The Constitution, art. I, § 7, so provides. " + FILLER + "article XI, section 5 provides",
    ],
)
def test_the_document_must_name_californias_constitution(document: str) -> None:
    assert _inferred(document) == []


def test_the_name_may_be_in_another_field() -> None:
    assert _inferred(FILLER + "article XI, section 5 provides", NAMED) == ["XI-5"]


@pytest.mark.parametrize(
    "text",
    [
        # Another document, or another constitution.
        "The charter provides otherwise, and article II, section 5 so states.",
        "The association's bylaws were amended. Under article III, section 1, it",
        "The declaration of trust employs auditors (art. V, § 1).",
        "County Administrative Code article XVIII, section 340.15, under which",
        "The Joint Powers Agreement, article IV, section 3, says",
        "as the MOU (art. IV, § 3) requires",
        "The JPA controls. Under article IV, section 3, a member may withdraw.",
        "under the memorandum of understanding overtime follows article IV, section 3.",
        "The federal Constitution differs. By article I, section 8, Congress",
        "contract clauses of the federal (art. I, § 10) constitution",
        "Ohio has a constitutional provision (art. XVIII, § 3) which",
        "article I, section 8, clause 18 furnishes Congress with the power",
        # An old number.
        "This was formerly article XII, section 19.",
        "under then article XI, section 11, a city",
        "Originally, it was in article IV, section 31; since 1974 it has been",
        "construing the predecessor provision, art. XI, § 5.",
        "adopted in 1970 replacing article XI, section 11 with nearly",
        "adopted at the Constitutional Convention of 1879 as article XII, section 19",
        # No section, a numeral no California article has, a footnote number.
        "as article XI requires",
        "as proscribed by section 11 of article XL. The statutes",
        "satisfying article XVI, section 18.15 Accordingly, the district",
    ],
)
def test_an_article_something_else_could_own_is_declined(text: str) -> None:
    assert _inferred(NAMED + FILLER + text) == []


def test_a_document_that_numbers_a_charters_articles_is_left_alone() -> None:
    document = NAMED + "(Charter, art. IV, § 4.02.) " + FILLER + "Article VIII, section 6 or "
    assert _inferred(document + "article VIII, section 6 applies") == []


def test_a_named_cite_keeps_its_own_form_and_counts_the_bare_ones() -> None:
    document = "(Cal. Const., art. XI, § 7.) " + FILLER + "within article XI, section 7, whether"
    (cite,) = extract(document, include_bare_articles=True)
    assert (cite.form, cite.depth, cite.inferred_depth) == ("constitution", 2, 1)
    assert extract(document)[0].depth == 1


def test_it_works_beside_a_corpus_default() -> None:
    cites = extract(
        NAMED + "Section 82044. " + FILLER + "article XI, section 5 provides",
        default_code="GOV", default_range=(81000, 91015), include_bare_articles=True,
    )
    assert {(c.code, c.section) for c in cites} == {
        ("CONS", "I-7"), ("GOV", "82044"), ("CONS", "XI-5"),
    }


@pytest.mark.parametrize(
    "owner",
    [
        "The Joint Powers Agreement, article II, section 1, creates the board. ",
        "Article II of the lease sets the rent. ",
        "The board is created by article II, section 1 of the Agreement. ",
        "(Franchise Agreement, art. II.) ",
    ],
)
def test_a_document_that_numbers_an_agreements_articles_is_left_alone(owner: str) -> None:
    text = NAMED + owner + FILLER + "Under article IV, section 3, a member may withdraw."
    assert _inferred(text) == []


@pytest.mark.parametrize(
    "noun",
    ["charter", "bylaws", "plan", "agreement", "contract", "lease", "treaty", "ordinance",
     "compact", "convention", "covenants", "declaration", "policy", "rules", "regulations",
     "MOU", "JPA", "deed", "indenture"],
)
def test_a_document_is_known_on_either_side_of_the_article(noun: str) -> None:
    """One list serves both sides. Two lists once disagreed."""
    assert _inferred(NAMED + FILLER + f"the {noun}, article IV, section 3, says") == []
    assert _inferred(NAMED + FILLER + f"article IV, section 3 of the {noun} says") == []
