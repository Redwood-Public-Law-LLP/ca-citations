"""The shared key standard (docs/AUTHORITY_KEY.md), run from its own cases."""

from __future__ import annotations

from typing import Any

import pytest

from ca_citations import extract, parse
from ca_citations.keys import LAW_CODES, AuthorityKey, authority_key, shared_cases

CASES = shared_cases()


def _id(case: dict[str, Any]) -> str:
    return str(case["name"])


@pytest.mark.parametrize("case", CASES["keys"], ids=_id)
def test_a_stored_value_gives_its_key(case: dict[str, Any]) -> None:
    key = authority_key(case["law_code"], case["section_num"], case["article"])
    assert key == AuthorityKey(*case["key"])
    assert authority_key(*key) == key  # a key is its own key


@pytest.mark.parametrize("case", CASES["different"], ids=_id)
def test_different_provisions_have_different_keys(case: dict[str, Any]) -> None:
    assert authority_key(*case["a"]) != authority_key(*case["b"])


@pytest.mark.parametrize("case", CASES["rejected"], ids=_id)
def test_what_is_not_a_key_is_refused(case: dict[str, Any]) -> None:
    with pytest.raises(ValueError):
        authority_key(case["law_code"], case["section_num"], case["article"])


def test_there_are_29_codes_and_the_constitution() -> None:
    assert len(LAW_CODES) == 30
    assert "CONS" in LAW_CODES


@pytest.mark.parametrize(
    "text",
    [
        "Gov. Code, § 54954.2",
        "Rev. & Tax. Code, § 30459.2A",
        "Pen. Code, § 1203.1ab",
        "Cal. Const., art. XIII D, § 6",
    ],
)
def test_parse_and_extract_agree_on_the_key(text: str) -> None:
    p = parse(text)
    (e,) = extract(text)
    assert authority_key(p.law_code, p.section_num, p.article) == authority_key(e.code, e.section)


def test_every_printed_action_maps_to_a_shared_one_or_to_none() -> None:
    actions = CASES["actions"]
    assert set(actions["statutory_record"].values()) == {*actions["shared"], None}


def test_no_two_acts_that_differ_share_a_key() -> None:
    acts = CASES["acts"]
    for case in acts["different"]:
        assert case["a"] != case["b"], case["name"]
        for act in (case["a"], case["b"]):
            fields = dict(zip(acts["fields"], act, strict=True))
            assert fields["chapter_kind"] in acts["chapter_kinds"]


def test_a_number_that_is_not_text_is_a_value_error() -> None:
    with pytest.raises(ValueError, match="not text"):
        authority_key("GOV", 65000)  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="not text"):
        authority_key("CONS", 0, "I")  # type: ignore[arg-type]


def test_a_null_code_is_a_value_error() -> None:
    with pytest.raises(ValueError, match="not text"):
        authority_key(None, "6", "XIII D")  # type: ignore[arg-type]


def test_an_article_printed_without_its_space_gives_one_key() -> None:
    """`extract` returns both XIIID-6 and XIII D-6 for this."""
    found = extract("Cal. Const., art. XIIID, § 6")
    assert {authority_key(e.code, e.section) for e in found} == {("CONS", "6", "XIII D")}
