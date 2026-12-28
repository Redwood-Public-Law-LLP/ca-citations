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
   around the whole number, and `SEC.` or `SECTION` before a constitutional
   section. The State's data has all of these.
3. **Keep what tells sections apart:** decimals, letter suffixes, and
   fractions. Section 622½ of the Penal Code is not section 622.
4. **Keep the case of a letter suffix.** Compare exactly.
5. **An article belongs to the key only for the Constitution.** Every article
   starts its own numbering. The State's `article` column also holds headings
   within codes; leave those out, or the same section gets two keys.
6. **Use an empty string, never null,** for an article or section that does not
   apply. In SQL, null does not equal null, so a join on null finds nothing.
7. **Refuse what does not fit.** A heading, a range, a subdivision, or a code's
   full name is not a key. Keep it in another field.
8. **Do not change the source.** Store or show the key beside the original
   value.

### What a key leaves out

- **The version.** Two versions of a section can be in the State's data at once,
  under one key. Identify a version by the act that made it (part 2).
- **The subdivision,** which belongs in its own field.
- **Regulations and other authority.** This package labels a California Code of
  Regulations citation `CCR-` and the title number; the rules here do not
  apply to it.

## 2. Acts

| Field | Holds | Example |
|---|---|---|
| `chapter_year` | The year in the citation | `1984` |
| `session_num` | `0` for a regular session, or the extraordinary session's number | `0` |
| `chapter_num` | The chapter | `225` |

Stats. 1984, ch. 225 is `1984`, `0`, `225`. An extraordinary session is named by
the year it met, which can differ from the year of the volume it is bound in.

`bill_id` means only the Legislature's own identifier, such as
`202520260AB123`. Put a printed designation such as `AB 123` in `bill_number`.
It is not unique, because numbers start again each session.

## 3. What an act did

One row says that one act did one thing to one provision:

| `action` | Meaning |
|---|---|
| `added` | The section is new at this number |
| `amended` | Its text changed |
| `renumbered` | It moved. `section_num` is the new number; `from_num` is the old one |
| `repealed` | It was removed |

The printed Statutory Record's abbreviations map to these:

| Printed | Shared |
|---|---|
| `Ad` | `added` |
| `Am` | `amended` |
| `R` | `repealed` |
| `RN` (at the old number) and `Ad (RN)` (at the new one) | one `renumbered` row |
| `S` ("Supplemented") | none |

- An entry with two actions, such as `R & Ad`, makes two rows, in the printed order.
- Join `RN` to `Ad (RN)` only where the act shows both numbers. Otherwise, leave
  `from_num` empty.
- Say where each row came from. When two sources disagree, keep both.

## 4. Using it

The test cases are in
[`authority_key_cases.json`](../src/ca_citations/authority_key_cases.json):

- `keys`: a stored value and the key it must give. Running a key through again
  must not change it.
- `different`: pairs that must never match.
- `rejected`: values that must be refused.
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
- `parse` reads "Pen. Code, § 622½" as section 622, without a warning. `scan`
  and `extract` skip it.
