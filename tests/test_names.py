"""names.json: the shared list of code names, shorthand, and named acts."""

from __future__ import annotations

import json
import re
from datetime import date
from importlib.resources import files

import pytest

from ca_citations import all_acts, find_acts
from ca_citations.codes import (
    _CANONICAL,
    ambiguous_codes,
    code_titles,
    resolve_code,
    shorthand_kind,
)

NAMES = json.loads(files("ca_citations").joinpath("names.json").read_text(encoding="utf-8"))
CODES = NAMES["codes"]
CSM = {code["law_code"]: code["csm"] for code in CODES}


def test_the_file_covers_the_29_codes_and_the_constitution() -> None:
    law_codes = [code["law_code"] for code in CODES]
    assert len(law_codes) == len(set(law_codes)) == 30
    assert "CONS" in law_codes


def test_code_titles() -> None:
    titles = code_titles()
    assert len(titles) == 30
    assert titles["GOV"] == "Government Code"
    # The old private table still gives the same answer to the tool that reads it.
    assert {e.law_code: e.title for e in _CANONICAL.values()} == titles


@pytest.mark.parametrize("code", CODES, ids=lambda c: c["law_code"])
def test_every_form_resolves_as_the_file_says(code: dict) -> None:
    ordinary = [code["title"], code["csm"], code["bluebook"], *code["other_names"]]
    kinds = [(ordinary, None), (code["acronyms"], "acronym"), (code["short_names"], "short name")]
    for forms, kind in kinds:
        for form in forms:
            entry = resolve_code(form)
            assert entry is not None, form
            assert (entry.law_code, entry.title) == (code["law_code"], code["title"])
            assert entry.confidence == ("medium" if form in code["warn"] else "high"), form
            assert shorthand_kind(form) == kind, form
    listed = {*ordinary, *code["acronyms"], *code["short_names"]}
    assert set(code["warn"]) <= listed, "a form in `warn` must be listed above it"


@pytest.mark.parametrize("form", NAMES["ambiguous"])
def test_ambiguous_forms_never_resolve(form: str) -> None:
    assert resolve_code(form) is None
    assert [c.law_code for c in ambiguous_codes(form)] == NAMES["ambiguous"][form]


@pytest.mark.parametrize("act", all_acts(), ids=lambda a: a.name)
def test_act_entries_are_complete(act) -> None:
    assert act.citation.startswith(CSM[act.law_code])
    assert act.places and all(p.startswith(CSM[act.law_code]) for p in act.places)
    # California Style Manual: "§§" and an en dash for a range, "§" for one section.
    assert not re.search(r"\d-\d", act.citation)
    assert ("§§" in act.citation) == ("–" in act.citation)
    assert act.name_source
    assert date.fromisoformat(act.checked)
    for name in (act.name, *act.aliases):
        assert act in find_acts(name)


@pytest.mark.parametrize(
    ("name", "citation"),
    [
        ("Brown Act", "Gov. Code, §§ 54950–54963"),
        ("the Ralph M. Brown Act", "Gov. Code, §§ 54950–54963"),
        ("ceqa", "Pub. Resources Code, §§ 21000–21189.91"),
        ("Prop 218", "Cal. Const., arts. XIII C, XIII D"),
        ("Planning & Zoning Law", "Gov. Code, §§ 65000–66499.58"),
    ],
)
def test_find_acts(name: str, citation: str) -> None:
    assert [act.citation for act in find_acts(name)] == [citation]


def test_a_shared_short_form_returns_every_act() -> None:
    assert [act.name for act in find_acts("PRA")] == [
        "California Public Records Act",
        "Political Reform Act of 1974",
    ]


@pytest.mark.parametrize("name", ["", "the", "Brown", "Brownfield Act", "Brown Act 54957"])
def test_only_the_whole_name_matches(name: str) -> None:
    assert find_acts(name) == ()
