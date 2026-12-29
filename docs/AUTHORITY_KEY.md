# The shared key for California authority

**Draft, version 1.** How a database names a code section, a constitutional
provision, or an act, so that records kept in different places can be matched.

It covers names only. A key does not show that a provision exists, is current,
or says what a document claims.

## 1. Provisions

A provision has three text fields, always used together:

| Field | Holds | Example |
|---|---|---|
| `law_code` | The Legislature's abbreviation: 29 codes, and `CONS` for the Constitution | `GOV` |
| `section_num` | The section number | `54954.2` |
| `article` | The constitutional article; an empty string for a code | `XIII D` |

| Provision | Key |
|---|---|
| Gov. Code, § 65000 | `GOV`, `65000`, `''` |
| Gov. Code, § 65000.5 | `GOV`, `65000.5`, `''` |
| Cal. Const., art. XIII D, § 6 | `CONS`, `6`, `XIII D` |
| Cal. Const., art. XIII D (the whole article) | `CONS`, `''`, `XIII D` |

### Rules

1. **Section numbers are text.** `7920.000` is not `7920`, and `5473.10` is
   not `5473.1`.
2. **Remove what is only punctuation or a label:** one final period, brackets
   around the whole number, spaces at either end, and `SEC.`, `Sec.`, or
   `SECTION` before a constitutional section. The State's data has all of these.
3. **Keep what tells sections apart:** decimals, letter suffixes, and
   fractions. Section 622½ of the Penal Code is not section 622. Write a
   fraction as one character (`½`). `622 1/2` is refused; convert it first.
4. **Keep the case of a letter suffix.** Compare exactly.
5. **Write an article as the State does:** a capital Roman numeral, then a space
   before any letter. `XIIID` and `xiii d` both become `XIII D`. An article and
   section stored as one value, `XIII D-6`, are split.
6. **An article belongs to the key only for the Constitution.** Every article
   starts its own numbering. The State's `article` column also holds headings
   within codes; leave those out, or the same section gets two keys.
7. **Use an empty string, never null,** for an article or section that does not
   apply. In SQL, null does not equal null, so a join on null finds nothing.
8. **Refuse what does not fit.** A heading, a range, a subdivision, or a code's
   full name is not a key. Keep it in another field. A label with no number,
   such as `SEC.`, is damaged data, not a whole article.
9. **Do not change the source.** Store or show the key beside the original
   value.

### What a key leaves out

- **The version.** Two versions of a section can be in the State's data at once,
  under one key. Identify a version by the act that made it (part 2).
- **The subdivision,** which belongs in its own field.
- **Regulations and other authority.** This package labels a California Code of
  Regulations citation `CCR-` and the title number; the rules here do not
  apply to it.
- **Codes no longer in force under their old names,** such as the Agricultural
  Code. They have no abbreviation in the State's data. Keep the printed name in
  another field and leave the key null; do not assign a current code's.

A record with no key must not match anything. Store null in all of its key
fields, not empty strings: two records with empty strings would match each other.

## 2. Acts

| Field | Holds | Example |
|---|---|---|
| `chapter_year` | The year of the chapter, as the State's data gives it | `1984` |
| `session_num` | `0` for a regular session, or the extraordinary session's number | `0` |
| `chapter_kind` | `statute` or `resolution` | `statute` |
| `chapter_num` | The chapter, without leading zeros | `225` |

Stats. 1984, ch. 225 is `1984`, `0`, `statute`, `225`. All four fields are text.

- **`chapter_kind` is required.** Statutes and resolutions are numbered
  separately. In 2026, chapter 99 is both a bill (SB 33) and a resolution
  (SCR 174). Legislative constitutional amendments are resolution chapters.
- **A session that met in two years** has chapters in both. Use the chapter's own
  year: SB 48 of the 1993–94 First Extraordinary Session is `1994`, `1`,
  `statute`, `26`.
- **Not covered:** an initiative, which has no chapter, and the Code Amendments of
  1873–74, which have no single year. Leave the act fields null, as for a
  provision with no key, and keep the source's own words in another field.
- **A few acts share all four fields.** When a new Legislature convened in
  December, its first resolution could take chapter 1 of a year that already had
  one: chapter 1 of 2012 is both AJR 23 (2011–12) and SCR 1 (2013–14). The
  State's data also gives two pairs of bills the same chapter. Where two acts
  match, use `bill_id` to tell them apart.

`bill_id` means only the Legislature's own identifier, such as
`202520260AB123`. Put a printed designation such as `AB 123` in `bill_number`.
It is not unique, because numbers start again each session.

## 3. What an act did

One row says that one act did one thing to one provision:

| `action` | Meaning |
|---|---|
| `added` | The section is new at this number |
| `amended` | Its text changed |
| `renumbered` | It moved. The key is the new place; `from_num` and `from_article` are the old one |
| `repealed` | It was removed |

The printed Statutory Record's abbreviations map to these:

| Printed | Shared |
|---|---|
| `Ad` | `added` |
| `Am` | `amended` |
| `R` | `repealed` |
| `RN` (at the old number) and `Ad (RN)` (at the new one) | one `renumbered` row |
| `S` ("Supplemented") | none |

- An entry with two or more actions, such as `R & Ad`, makes a row for each, in
  the printed order.
- `from_article` is needed because a constitutional section can move between
  articles: article I, section 8 was section 18 of article XX. It is an empty
  string for a code. Write `from_num` and `from_article` by the rules in part 1:
  "Art. 20" is `XX`.
- Join `RN` to `Ad (RN)` only where the act shows both numbers. Otherwise, make a
  row for each and leave the unknown side null: `from_num` for `Ad (RN)`, and
  `section_num` for `RN`. In the Constitution, the article on that side is
  unknown too. Use null for what is unknown: an empty `section_num` would mean a
  whole article.
- In `Am & RN`, the `amended` row takes the number the entry is printed under,
  which is the old one. The `renumbered` row connects the two.
- A move from one code to another is two rows, `repealed` and `added`. If the
  source calls it a renumbering, keep its words in another field.
- Any other abbreviation has no shared action. Keep it as printed.
- Say where each row came from. When two sources disagree, keep both.

## 4. Using it

The test cases are in
[`authority_key_cases.json`](../src/ca_citations/authority_key_cases.json):

- `keys`: a stored value and the key it must give. Running a key through again
  must not change it.
- `different`: pairs that must never match.
- `rejected`: values that must be refused.
- `acts`: the fields in part 2, and acts that must never match.
- `actions`: the mapping in part 3.

In Python:

```python
from ca_citations.keys import authority_key

authority_key("CONS", "SEC. 6.", "XIII D")
# AuthorityKey(law_code='CONS', section_num='6', article='XIII D')
```

In another language, copy the JSON file into the project's tests and run its own
code against it. Note the version copied. A change to any existing answer
raises `version`.

## Known gaps in this package

- `extract` returns a constitutional section as one value, `XIII D-6`.
  `authority_key` reads that form. Changing `extract` would alter stored
  indexes, so it is left alone.
- `ParsedCitation.article` is null for a code. `authority_key` accepts null.
- `scan` and `extract` skip a section with a fraction, such as "Pen. Code,
  § 622½", so it is missing from what they return. `parse` reads it.
