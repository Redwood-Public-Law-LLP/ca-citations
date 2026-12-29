# ca-citations

Finds and parses California legal citations in prose: code sections, the
California Constitution, the California Code of Regulations, Attorney
General opinions, and California case reporters. Pure Python; pydantic is the only dependency. No database,
no network.

Written for California public-agency law practice, where citations follow the
California Style Manual (4th ed.) and lawyers write "Section 241 of the Public
Utilities Code" as often as "Pub. Util. Code, § 241."

## Use

```python
from ca_citations import extract, parse, scan

parse("Cal. Gov. Code § 54953(a)")              # one citation string -> ParsedCitation
scan("... Gov. Code sections 54950-54962 ...")  # every citation in prose -> [SpannedCitation]
extract(opinion_text)                           # index rows, deduped on (code, section)
```

- **`scan`** is for checking a draft. It finds as much as it can, including
  codes inferred from context (`Id.`, a "further statutory references are to
  the X Code" note, the last code named). Every result says how its code was
  found in `attribution`; only `"named"` means the code is written beside the
  section.
- **`extract`** is for building an index. It keeps only citations whose code
  the text names, leaves out "former" sections, and records the first section
  of a range. It adds CCR and AG-opinion citations and the verbatim quotation
  or parenthetical that follows a cite.
  With `include_declared=True` it also keeps a bare section whose code comes
  from the document's own "further statutory references are to the X Code"
  note. That is an inference (93% agreement with a careful reader on 258
  opinions), so it is labeled: `declared_depth` counts those occurrences, and
  a citation with no named occurrence has a form ending in `-declared`. A bare
  cite is declined when something nearby could own it instead: another code or
  source cited just before it, or words after it such as "of title 42". It is
  also declined when an abbreviation, a title, a private instrument or a local
  code sits against it ("ORS § 475.323", "the lease, at section 12"), when
  the document elsewhere ties the number to something else ("section 12.10 of
  the Plan"), when a list it sits in says at its end what it belongs to
  ("sections 1981 and 1983 of title 42"), and when "Section" is capitalized
  mid-sentence, which marks quoted statutory text. In a sample of 80 kept rows
  read against the opinions, 7 were wrong before these guards. The guards were
  written from that sample, so its precision after them is not yet measured.
  Known gaps: a federal statute cited bare ("the federal statute, section
  922(g)"), a lowercase "section" inside a quoted regulation, and another
  code's cite more than about 200 characters back.
  With `include_bare_articles=True` it also keeps a bare "article XI, section
  5" when the document cites an article of the California Constitution by name
  somewhere. That is an inference too: `inferred_depth` counts it, and a
  citation nothing names has the form `constitution-inferred`. It is declined
  near another constitution, another state, a charter, or bylaws, and when the
  text calls the number an old one. On 661 Attorney General opinions, 46 of the
  56 rows it added in the half held back for checking were right (one reader).
  Four of the ten wrong rows are now declined, by guards written from that
  half, so its precision after them is not yet measured. Known gap: an old
  number that nothing beside it calls old, as in a quotation from an old case.

- **`case_cites`** finds full reporter citations to California opinions and
  gives each in California Style Manual form: the Official Reports (Cal.
  through Cal.5th; Cal.App. through Cal.App.5th; the appellate division
  supplements), California Reporter (Cal.Rptr. through Cal.Rptr.3d), and
  Pacific Reporter (P. through P.3d). Spacing is not significant ("117 Cal.
  App. 5th 388" reads as "117 Cal.App.5th 388"), and a pinpoint is kept apart.
  Only full citations are found, never a short form, "supra," or "Id." It is
  separate from `extract`, whose output it does not change.

  ```python
  from ca_citations import case_cites

  [c.cite for c in case_cites("which appears at 117 Cal.App.5th 388, 340 Cal.Rptr.3d 306.")]
  # ['117 Cal.App.5th 388', '340 Cal.Rptr.3d 306']
  ```

## Names

[`src/ca_citations/names.json`](src/ca_citations/names.json) is the one list of
names for the 29 codes and the Constitution, and of acts known by name. It is
plain JSON so that tools in other languages can copy it, with a test that fails
when the copy drifts.

**To add or change a name,** edit that file and open a pull request. A
maintainer approves every name before it merges, because a wrong one sends every
reader to the wrong law. The tests check that each form resolves the way the
file says.

### Codes

Each code has its title, its California Style Manual and Bluebook
abbreviations, other names, and lawyers' shorthand ("GC," "H&S," "W&I"). A form
listed under `warn` resolves at medium confidence with a warning.

- **`parse` and `resolve_code`** accept shorthand in any case, because someone
  is naming a code. A two-letter acronym comes back at medium confidence with
  a warning.
- **`scan` and `extract`** read whole documents, where "GC" may be a general
  contractor. They accept an acronym only in capitals directly before a section
  marker ("GC § 54950"), never after one ("section 5 of the LC") or after "the."
  They never accept a short name without "Code" ("Fish & Game, section 5").
- **"EC"** could be the Evidence Code or the Education Code, so it never
  resolves. `parse` says which codes it could mean, `ambiguous_codes` lists
  them, and `scan` leaves the citation out.

### Acts

```python
from ca_citations import find_acts

[a.citation for a in find_acts("Brown Act")]   # ['Gov. Code, §§ 54950–54963']
[a.name for a in find_acts("PRA")]             # the Public Records Act and the Political Reform Act
```

`find_acts` returns every act that goes by exactly that name. The list is short
and curated: an empty result means the act is not on it, not that no such act
exists. Each entry says what the name rests on (`name_source`) and when it was
last checked against the codes (`checked`). Recheck an entry when its sections
are renumbered.

Nothing here establishes that a provision exists, is current, or is good law.
Verify against the official code text, and KeyCite before relying on any
authority.

## The shared key

[`docs/AUTHORITY_KEY.md`](docs/AUTHORITY_KEY.md) is a draft standard for naming a
code section, a constitutional provision, or an act the same way in every
database. `ca_citations.keys.authority_key` implements it for provisions, and its
test cases are a JSON file any project can copy.

## Develop

```bash
uv sync --extra dev
```

```bash
uv run pytest -q
```

```bash
uv run ruff check src tests && uv run mypy src
```
