# Agent guidelines for rm11_import

This is a Gramps import addon that reads a RootsMagic 11 tree
(`.rmtree`) and writes it into the Gramps family tree the user has
open. The rules below are the ones that matter when changing it.

## The shape of the code

The package is split in two, and the split is the point:

- `rmimport/reader.py` and `rmimport/records.py` know about SQLite and
  nothing about Gramps. They read a RootsMagic file into frozen
  dataclasses.
- `rmimport/rmtemplate.py` holds RootsMagic's source template
  language. It is a fact about the RootsMagic file format, like
  `rmimport/rmdate.py` and `rmimport/rmfields.py`, and it knows
  neither SQLite nor Gramps.
- `rmimport/builders.py` and the `gramps*.py` modules know about Gramps
  and nothing about SQLite. They turn those dataclasses into Gramps
  objects.
- `rmimport/importer.py` is the only place that touches a database.

**Never import `gramps.gen.lib` from `reader.py` or `records.py`, and
never import `sqlite3` from `builders.py`.** The split is what lets
each half be tested on its own — the reader half against a synthetic
RootsMagic file with no Gramps installed, the builder half with
hand-built records and no database.

## Rules the code follows

- **Nothing is dropped silently.** Anything RootsMagic holds that
  Gramps cannot hold is *counted* and reported in the import report,
  not quietly discarded. If you add a mapping, add the corresponding
  count to `reader._count_orphans` if it can lose something.
- **Nothing is invented.** Where RootsMagic has no value, Gramps gets
  nothing — an empty field, not a guess. A RootsMagic fact type of the
  researcher's own becomes a Gramps *custom* event type carrying their
  wording; it does not become a near-miss built-in type.
- **The RootsMagic identity is kept.** Every imported object carries
  the RootsMagic id it came from, as a `_UID` attribute (a person's
  RootsMagic UUID) or a `_RMID` attribute (everything else). This is
  what lets a researcher trace an imported object back.
- **Handles are minted, not derived.** Handles come from
  `gramps.gen.utils.id.create_id()`. A handle derived from the
  RootsMagic id would collide the second time the same tree was
  imported into one Gramps tree, and a colliding handle aborts the
  write with an opaque database error.
- **The addon is installed from a release.** It ships as the
  `Rm11Import.addon.zip` attached to a GitHub release, and Gramps
  installs that zip — from the release download, or from the addon
  server that serves the same file. There is no local install script,
  and the zip is the only artifact a user needs.

## Things that are easy to get wrong

- **RootsMagic's `PersonTable.Sex` is 0 = male, 1 = female,
  2 = unknown.** Gramps' `Person.FEMALE` is 0 and `Person.MALE` is 1 —
  the orders are not the same, so the mapping is written out in
  `mapping.SEX_MAP` rather than passed through.
- **RootsMagic's `MasterID` means two different things.** On a place
  row (`PlaceType` 0 or 1) it is the canonical record for the name; on
  a place *detail* row (`PlaceType` 2) it is the parent place. Read
  `PlaceType` first.
- **A citation's page is in its `Fields` blob, not in `RefNumber`.**
  `RefNumber` is RM's "Detail Ref#" — a reference number for the
  citation. The page is one of the detail fields in the `Fields` BLOB,
  which is XML: `<Root><Fields><Field><Name>Page</Name><Value>p.
  295</Value></Field>…</Fields></Root>`. The templates call the page
  field "Page" or "Page Number", so match it by name.
  `rmimport.rmfields` parses the blob; the field values are XML
  escaped, so a value that holds RootsMagic markup reads back as that
  markup.
- **A citation's content is one note per RootsMagic string, and each
  note is one line.** Gramps gives a citation a source and a page and
  nothing else, so the rest of what a RootsMagic citation holds arrives
  as notes. Do not pack it into one note with labels and line breaks: a
  note that sprawls over five labelled lines reads as a dump of the
  import rather than as the researcher's citation. The detail fields
  are a list of name/value rows, and they go out as one line of
  `name: value` pairs separated by semicolons — which is how the
  researcher's own Gramps tree holds them. The rendered citation comes
  first: it is the note that carries RootsMagic's styling, so it is the
  one a researcher meets first.
- **A citation's text is rendered from the source template.**
  RootsMagic renders a citation from the master source's fields and the
  citation's own, through the source template in
  `SourceTemplateTable`, and writes the result onto the citation row
  only where it has rendered it itself. Where it stored nothing — which
  is what a citation with no fields of its own looks like, every field
  it is rendered from being on the source — the rendering is worked
  out here by `rmimport.rmtemplate`, which reads RootsMagic's own
  template language: fields in square brackets, options after colons,
  switches and formatting codes in angle brackets. RootsMagic's own
  wording wins where the file has it: the stored rendering is the
  wording the researcher sees, and it may have been customised. The
  bibliography is the source's own entry in a report's list of
  sources, so it hangs off the source rather than off a citation.
- **A field option that needs a field's kind cannot be applied
  without it.** `:Reverse`, `:Surname`, `:Year` and the rest need to
  know whether the field holds a name, a place or a date, and
  RootsMagic keeps that in the template's field definitions. Where
  those cannot be read, the shape of the value is used instead, and
  the rendering is close to RootsMagic's rather than identical — say
  so rather than claiming otherwise.
- **A source's and a citation's detail fields become Gramps
  attributes.** RootsMagic's source and citation templates ask for a
  set of fields — the author, the publisher, the page, the
  access date — and the researcher fills in what they know.
  Each field that has a value becomes an attribute of its own,
  carrying the template's own field name as the attribute's type, on
  the source or the citation the field belongs to. Gramps gives both a
  *source* attribute rather than a plain one, so the same helper
  builds both. A field value holding RootsMagic's markup comes across
  as plain text: a Gramps attribute carries no styling, and a literal
  tag in the value would read as a defect. The fields stay in the
  citation's notes as well, where the styling survives.
- **RootsMagic's coordinates are fixed point**, scaled by ten million.
  `Latitude` 51,507,400 is 51.5074 degrees north.
- **`NameTable.NameType` is the name's *kind*, and `NameTable.IsPrimary`
  says which row is the primary name.** They are separate facts, and
  RootsMagic keeps them apart. RM's own lookup for the kind is
  0 = unspecified, 1 = AKA, 2 = Birth, 3 = Immigrant, 4 = Maiden,
  5 = Married, 6 = Nickname, 7 = Other Spelling. The primary name is
  the row flagged `IsPrimary = 1`; every other row for that person is
  an alternate name, whatever its kind. Reading the kind as the
  primary flag drops names — RootsMagic records a married name as an
  "unspecified" kind that is not the primary one, and that row
  disappears. The rule for the primary is `rmread`'s, so the two tools
  never disagree about which name is the primary: the flagged row
  wins, and the earliest by `SortDate` and then `NameID` takes the
  rest. A row whose `IsPrimary` is NULL is never promoted — "not
  recorded" is not "yes".
- **`ChildTable.RelFather` / `RelMother` are relationship codes, and 0
  is Birth.** RootsMagic's own lookup is 0 = Birth, 1 = Adopted,
  2 = Step, 3 = Foster, 4 = Related, 5 = Guardian, 6 = Sealed,
  7 = Unknown. Read as a boolean, 0 (Birth) becomes "no relationship"
  and 1 (Adopted) becomes a biological child. The codes are carried
  through as they are and translated in `rmimport.mapping`.
  Related, Guardian and Sealed have no Gramps equivalent and become
  Gramps *custom* relations carrying RootsMagic's wording — a
  deliberate choice over rm2gramps, which maps all three to "Unknown",
  because collapsing three distinct research statements into one loses
  what the researcher said.
- **`EventTable.OwnerType` is not the global link-table enum.** For
  events it is 0 = person, 1 = family, 2 = source. For the
  `*LinkTable`s it is 0 = person, 1 = family, 2 = event, 3 = source,
  4 = citation.
- **RootsMagic's citation link table uses two owner types outside the
  enum** — 7 and 19 — for a citation attached at the person level.
  `rmread.linktables.walk_citation_links` folds them into the person
  bucket. Use that walker rather than writing your own query.
- **Gramps' `GrampsType.set()` matches on the *translated* string.**
  `EventType.set("Birth")` becomes a custom type in a Gramps running
  in another language. Use `set_from_xml_str()` for English names.
- **A `.gpr.py` file is executed with a prepared environment** that has
  a gettext function as `_` and **no `__file__`**. Do not call
  `get_addon_translator(__file__)` there.
- **A `.gpr.py` must use the `register` Gramps provides, not one it
  imports.** Gramps executes the file in an environment where
  `register` is a recorder, and when the addon manager inspects a
  downloaded archive it is that recorder it is looking for. An addon
  that does `from gramps.gen.plug._pluginreg import register` shadows
  it: the addon looks as if it registered nothing, and the addon
  manager quietly declines to install it. The official addons use the
  bare `register(IMPORT, ...)` for this reason.
- **A zip offered to the addon manager has to list its directories.**
  Gramps' extractor creates each directory it finds in the archive with
  `os.mkdir`, which creates no parents. An archive without directory
  entries leaves it writing files into directories that were never
  made, and the install is skipped.
- **`user.callback(percentage, text=...)` raises `TypeError`** under
  the GTK GUI, because the progress callback it is wired to takes one
  argument. Use the `user.progress()` context manager instead — it
  works in both the GUI and the command line.

## Testing

- **Never open a real `.rmtree` file in the test suite.** The tests
  build a synthetic one with `tests/fixture.py`, which is the same rule
  `rmread` keeps. Real RootsMagic files hold living people's records.
  `scripts/smoke_test.py` is the exception, and only in the sense that
  it is an operator tool: it takes a path on the command line, runs
  locally, and puts nothing from the file into the repository.
- Tests use `unittest`, in files named `test_*.py`, under `tests/`.
- Run them with:

  ```powershell
  python -m unittest discover -s tests -t . -p "test_*.py"
  ```

- A new mapping needs a test on both sides: a builder test that
  checks the Gramps object, and an end-to-end test that checks it
  landed in a real tree.
- **Every reference must resolve.** An end-to-end test checks that no
  object points at a handle that is not in the tree. A note is the easy
  one to get wrong: a Gramps note added without a handle is quietly
  given a new one by the database, so the note lands in the tree while
  everything that was meant to point at it points at nothing.
- `tests/_gi_stub/` stands in for PyGObject on machines that have none.
  It is only put on the path when the real `gi` cannot be imported.

## House style

- GPL-2.0-or-later header on every new `.py` file.
- Imports grouped under comment banners: standard Python, Gramps
  modules, then this package.
- `from __future__ import annotations` at the top of every module.
- Docstrings say *why*, not *what*. A comment that restates the code
  is noise; a comment that records a decision, an evidence source or a
  trap is worth keeping.
- Black formatting.

## Before you commit

- The full test suite passes.
- The addon still appears in Gramps' import menu, and the zip in the
  release still installs — a release is how the addon is installed.
- Anything the change makes worse for a researcher — a field that stops
  being imported, a note that loses its styling — is mentioned in the
  README's "Known limits" section.
