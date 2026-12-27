# Rm11Import — a RootsMagic 11 import addon for Gramps

Import a RootsMagic 11 tree straight into the Gramps family tree you
have open.

RootsMagic exports to GEDCOM and nothing else, and the GEDCOM
round-trip throws away the things a researcher actually works with: the
precise fact types, the full citation detail, the multimedia links and
the place structure. This addon reads the RootsMagic database itself
and puts the records into Gramps as Gramps objects — people, families,
events, places, sources, citations, notes, media and repositories, all
of them, wired to each other.

## Installing

The addon is installed from its release. Every release carries the addon
as `Rm11Import.addon.zip` — the addon as Gramps unpacks it:

<https://github.com/tmills80/rm11_import/releases>

Download `Rm11Import.addon.zip` from the latest release. In Gramps, open
**Tools → Plugin Manager** and go to the **Addons** tab. At the bottom
of that tab is a **Path to Addon** field: put the path to the zip you
downloaded in it — the button next to the field opens the file chooser —
and press **Install Addon**.

Restart Gramps afterwards, and the importer is under **File → Import →
RootsMagic 11**.

If you would rather unpack it by hand, the zip holds a directory called
`Rm11Import`, and it goes in the Gramps user plugin directory:

| Platform | Where the addon goes |
|---|---|
| Windows | `%APPDATA%\gramps\gramps60\plugins\Rm11Import\` |
| Linux | `~/.local/share/gramps/gramps60/plugins/Rm11Import/` |
| macOS | `~/Library/Application Support/gramps/gramps60/plugins/Rm11Import/` |

### From the addon server

The addon is also published as an **addon server**, so Gramps can
install and update it itself. In Gramps, open **Tools → Plugin Manager**,
go to the **Addons** tab, and add this project:

```
https://tmills80.github.io/rm11_import
```

Name it whatever you like and tick it to enable it, then press
**Refresh**. The addon appears in the list with an **Install** button.
Restart Gramps afterwards and the importer is under
**File → Import → RootsMagic 11**.

An addon server is three things: a JSON listing of the addons it
offers, a directory of downloads, and a base URL that reaches both.
They live in `docs/`, which GitHub Pages serves:

| Path | What it is |
|---|---|
| `docs/listings/addons-en.json` | The listing Gramps reads. |
| `docs/download/Rm11Import.addon.zip` | The addon, as Gramps unpacks it. |

`scripts/make_addon_package.py` builds the package and writes the
listing, both from the `.gpr.py`, so the version in the listing cannot
drift away from the version the addon declares — a version that
disagrees makes Gramps offer an update that installs the same thing.
Run it after changing the addon:

```powershell
python scripts/make_addon_package.py
```

### Gramps versions

Gramps refuses to load an addon whose `gramps_target_version` does not
match its own version *exactly*, so this addon is built for one
version at a time. It currently targets **Gramps 6.0**.

The code itself works on Gramps 6.1 as well — the APIs it uses are the
same in both. To build it for 6.1, change one line in
`Rm11Import.gpr.py`:

```python
gramps_target_version="6.1",
```

and change the `gramps60` in the table above to `gramps61`.

## Using it

Choose **File → Import → RootsMagic 11** and select a `.rmtree` file.
The import runs in one transaction: if anything goes wrong, the tree is
left exactly as it was.

When it finishes, Gramps shows an **Import Statistics** dialog with
the number of each kind of object that came across, and a list of
anything that did not — citations with no owner, media with no file
path, and so on. Nothing is dropped silently.

### What ends up where

| RootsMagic | Gramps | Notes |
|---|---|---|
| `PersonTable` | Person | Sex 0/1/2 → male/female/unknown. The RootsMagic UUID is kept as a `_UID` attribute. |
| `NameTable` | Name | The name RootsMagic flags as primary becomes the primary name, and every other name becomes an alternate name — including a married name, which RootsMagic records as an "unspecified" kind. The kind of an alternate name — birth, married, maiden, alias, immigrant — becomes the Gramps name type. |
| `EventTable` | Event | The RootsMagic fact type becomes a Gramps event type; a fact type of your own becomes a Gramps *custom* event type carrying your wording. |
| `FamilyTable`, `ChildTable` | Family | A family with two parents is "Married"; one parent is "Unknown". The child's relationship to each parent comes across too: Birth, Adopted, Step and Foster are Gramps relations of the same name; Related, Guardian and Sealed have no Gramps equivalent and become *custom* relations carrying RootsMagic's own wording. |
| `PlaceTable` | Place | A place that duplicates its master record is collapsed onto the master. A place *detail* (a site inside a place) becomes a place enclosed by the place it belongs to. |
| `SourceTable` | Source | The reference number becomes a source attribute. The source's own detail fields — the author, the publisher, the date of publication — become an attribute each, carrying the source template's own field name. |
| `CitationTable` | Citation | The page is the citation's own page reference, read from its detail fields, and each detail field becomes an attribute carrying the source template's own field name. Everything else the citation holds — its name, its detail fields, the footnote RootsMagic renders from them, and its reference number — comes across as notes on the citation, one RootsMagic string per note. |
| `SourceTemplateTable` | — | The source template's formats, applied to the fields the citation holds, so that a citation RootsMagic did not store a rendering for arrives with the citation text RootsMagic shows. The bibliography goes on the source, which is where it belongs in a report's list of sources. |
| Inline notes | Note | RootsMagic's `<b>` and `<i>` markup becomes Gramps style tags, so bold and italic survive, and a link keeps its own address. |
| `MultimediaTable` | Media | The URL is preferred over the file path, and the MIME type follows the RootsMagic media kind. |
| `AddressTable` | Repository | An address a source points at is the repository that holds it, and the note on it comes across as a repository note. |

### Keeping the RootsMagic identity

Every imported object records where it came from, so it can always be
traced back to the RootsMagic record it was made from. A person carries
the RootsMagic UUID as a `_UID` attribute; families, events, sources,
citations and media objects carry their RootsMagic table and id as a
`_RMID` attribute, which reads as `Event:12`.

Gramps gives places, repositories and notes no attribute slot, so those
three cannot carry theirs. Nothing is faked into their names or codes
to make up for it.

### Dates

RootsMagic does not keep a date as the researcher's own words. It keeps a
fixed-layout code — `D.+18910405..+00000000..` — and renders the words
from it. The importer reads the code and builds the Gramps date from it,
and writes the words RootsMagic would have shown (`5 Apr 1891`) beside it,
so a date Gramps could not make sense of is still readable in the Gramps
UI rather than being lost.

The qualifiers come across as well. "About" and "circa" become Gramps
modifiers, "estimated" and "calculated" become Gramps qualities, and the
confidence words — "probably", "possibly", "likely" — become "estimated",
which is the nearest Gramps has; "certain" is the same as no qualifier at
all. A double-dated year, 1675/6, becomes a Gramps double date.

Two dates that RootsMagic holds as alternatives — `or` — keep the first as
the value and both in the text. The count of the affected dates is in the
import report.

RootsMagic holds three kinds of date that need more than the layout says,
and the importer reads all three:

- A **Quaker date** is stored in the Quaker calendar, whose year began in
  March. `Q.+15881112..+00000000..` is "12da 11mo 1588", which is 12
  January 1589. The Gramps date is that Gregorian date — the same one
  RootsMagic sorts by — and the words RootsMagic shows stay in the text.
- A **quarter date** stores the quarter where a month would be. Gramps has
  no quarter, so the year comes across and the quarter (`Q1 2014`) stays in
  the text. The count of these is in the import report.
- A **day whose month RootsMagic does not have** comes across as a day
  without a month, the way RootsMagic writes it: "13 ??? 1921".

### Private and living people

RootsMagic's private flag becomes the Gramps privacy flag. RootsMagic
also has a separate "living" flag, and Gramps has no equivalent, so
the number of living people is reported rather than guessed at.

## Known limits

- **Media paths point at the original researcher's machine.** The
  import carries the path across faithfully; the files do not move
  with it. Point Gramps' media base directory at the RootsMagic media
  folder to find them.
- **RootsMagic's own rendered citation strings come across as notes.**
  `ShortFootnote`, `Footnote` and `Bibliography` are the output of
  applying a source template. Gramps renders its own footnotes from the
  citation's own fields, so the RootsMagic wording is kept in the
  citation's notes rather than in the Gramps footnote, where it would be
  rendered a second time. Each RootsMagic string gets a note of its own
  and each note is a single line: the citation's detail fields come
  across as one line of `name: value` pairs, separated by semicolons.
  The rendered citation comes first, because it is the note that carries
  RootsMagic's bold and italic — the rest of a citation's notes hold no
  styling at all, RootsMagic having none to give.
- **A citation RootsMagic stored no rendering for is rendered here.**
  RootsMagic renders a citation from the master source's fields and the
  citation's own, through the source template, and writes the result
  onto the citation row only where it has rendered it itself. Where it
  stored nothing, the importer works the rendering out from the template
  and the fields the citation holds — which is what a citation with no
  fields of its own needs, every field it is rendered from being on the
  source. That rendering is the importer's own rather than RootsMagic's
  own wording, and it is close but not always identical:

  - A field option that needs to know whether the field holds a name, a
    place or a date — `:Reverse`, `:Surname`, `:Year` and the rest —
    depends on the template's field definitions. Where those cannot be
    read, the shape of the value is used instead: three or more parts
    in it is a place, a value written as a date is a date, and anything
    else is a name.
  - Underline, small caps, superscript and subscript are dropped, since
    a Gramps note has no tag for them. Their text is kept. Italic and
    bold come across as styles, as everywhere else.
  - The gender, living and plural switches are about people, and a
    source template has no people to ask about, so they render as
    nothing.

  A citation that has neither a rendering of RootsMagic's own nor a
  template to work one out from is counted in the import report.
- **A citation's page is recognised by its field name.** RootsMagic
  keeps the page among the citation's detail fields, and the templates
  call it "Page" or "Page Number". A template that calls it something
  else has no page to be read, and the citation's own reference number
  stands in for it.
- **A field value that holds RootsMagic's markup comes across as
  plain text.** A Gramps attribute holds a name and a value and no
  styling, so the markup is resolved to plain text in the attribute
  rather than left as a literal tag in the value. A citation's detail
  fields keep their styling in the citation's notes, where
  RootsMagic's own wording is still to be read.
- **A detail field with a value but no name is counted, not imported.**
  Gramps gives an attribute its type as well as its value, so a field
  the source template left unnamed has no type to come across as. The
  count of those is in the import report.
- **A citation attached to a source loses that attachment.** Gramps
  sources cannot own citations. The citation itself still comes across,
  and the count of those attachments is in the import report. A citation
  attached to another citation is lost the same way, and counted the
  same way.
- **RootsMagic's place hierarchy is in the place name, not in a
  column.** There is no parent-place column in the RootsMagic schema
  to read a hierarchy from, so a place's name is carried across as
  written. Places that are *details* of another place (a site inside a
  place) do carry their parent across, because RootsMagic does record
  that.
- **Dates come across in the Gregorian calendar.** RootsMagic keeps no
  calendar of its own, so a date before 1752 is read as the Gregorian
  date the researcher wrote. Gramps holds a double-dated year as a Julian
  date, which is Gramps' own rule for double dates rather than a choice
  made here.
- **A date RootsMagic could not read is kept as words.** A literal date
  the researcher typed comes across as text rather than as a parsed date.
  The count of the affected dates is in the import report.
- **A quarter date loses its quarter.** Gramps has no quarter of the year,
  so only the year of such a date comes across; the quarter itself is in
  the date's text. The count of the affected dates is in the import report.
- **A qualifier on the second end of a range is kept in the text.** A
  qualifier belongs to the date it sits on — "about 1955" in "bet 1859 and
  about 1955" — and Gramps holds one qualifier for a whole date, so the
  word stays in the text. The count of the affected dates is in the import
  report.
- **A modifier in a form this importer does not recognise is dropped.**
  Gramps has no equivalent for one, so the modifier is lost, and the date
  says so in its text — `[unknown modifier]`. The count of the affected
  dates is in the import report.
- **Three of RootsMagic's parent-child relationships have no Gramps
  equivalent.** RootsMagic can say Related, Guardian or Sealed; Gramps
  cannot. Those three arrive as Gramps *custom* relations carrying
  RootsMagic's own wording, rather than as a near-miss built-in type.
  A relationship code the importer does not recognise at all is counted
  in the import report and arrives as "Unknown".
  (`rm2gramps`, the command-line converter, maps those three to
  "Unknown" instead, so the same tree reads slightly differently in
  the two tools.)

## Layout

```
Rm11Import.py          the entry point Gramps calls
Rm11Import.gpr.py      the plugin registration
rmimport/              the mapping layer
    reader.py          RootsMagic → intermediate records (SQL only)
    records.py         the intermediate record types
    builders.py        intermediate records → Gramps objects
    mapping.py         the RootsMagic/Gramps vocabulary tables
    rmdate.py          RootsMagic's date vocabulary
    rmfields.py       RootsMagic's citation detail fields
    grampsdate.py       RootsMagic dates → Gramps dates
    grampsnote.py       RootsMagic markup → Gramps notes
    handles.py         RootsMagic identity → Gramps handle
    importer.py        the write into the Gramps tree
rmread/                the read-only RootsMagic reader (vendored, MIT)
tests/                 the test suite
```

The split is deliberate. The reader half knows about SQLite and
nothing about Gramps; the builder half knows about Gramps and nothing
about SQLite. Each can be tested on its own.

## Running the tests

The tests never open a real RootsMagic file — they build a synthetic
one, the same way `rmread` does.

```powershell
python -m unittest discover -s tests -t . -p "test_*.py"
```

On a machine with no PyGObject, a small stub stands in for the one
name Gramps' `gen` layer needs (`GLib`, for the user's data
directories). On a machine that has PyGObject, the real thing is used.

## Trying it on a real file

The test suite never opens a real RootsMagic file — real files hold
living people's records — so there is a separate script for trying the
addon against one on your own machine:

```powershell
python scripts/smoke_test.py "C:\path\to\your.rmtree"
```

It reads the file, imports it into a scratch Gramps tree, and checks
three things: that the counts in the tree are the counts that should
have arrived, that the import report agrees with the tree, and that
every reference in the tree points at something that is actually there.
It prints what it finds and exits non-zero if something is wrong.

To start from a tree that already holds data rather than an empty one,
pass it:

```powershell
python scripts/smoke_test.py "C:\path\to\your.rmtree" --tree "C:\path\to\gramps\tree"
```

The tree is **copied** first and the import goes into the copy. A tree
that is open in a running Gramps is written by that process from its own
in-memory copy; writing underneath it from another process risks a torn
tree, and the running Gramps would not show the new objects anyway. So
this script never touches your tree — to import into the tree you have
open, use **File → Import → RootsMagic 11** in Gramps itself.

## Third-party code

`rmread/` is a verbatim copy of
[rmread](https://github.com/tmills80/rmread) at commit `b220154`,
which is MIT licensed; its licence is kept alongside it. It is vendored
rather than depended on because RootsMagic readers need it, it is
standard-library only, and a Gramps addon has to work from a single
directory with no install step.

## Licence

GPL-2.0-or-later, the same licence Gramps and its addons use.
