# ca-citations

Finds and parses California legal citations in prose: code sections, the
California Constitution, the California Code of Regulations, and Attorney
General opinions. Pure Python; pydantic is the only dependency. No database,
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
  also declined when an abbreviation or a treatise title sits against it
  ("ORS § 475.323"), when the document elsewhere ties the number to something
  else ("section 12.10 of the Plan"), when a list it sits in names another
  code at its end, and when "Section" is capitalized mid-sentence, which marks
  quoted statutory text. In a hand-read sample of 80 kept rows, 7 were wrong
  before these last guards; they cost 2 of the 73 correct ones.

Neither establishes that a provision exists, is current, or is good law.
Verify against the official code text, and KeyCite before relying on any
authority.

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
