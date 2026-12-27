#
# Rm11Import — RootsMagic 11 import addon for Gramps
#
# Copyright (C) 2026  Tristan Mills
#
# This program is free software; you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation; either version 2 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License along
# with this program; if not, write to the Free Software Foundation, Inc.,
# 51 Franklin Street, Fifth Floor, Boston, MA 02110-1301 USA.
#

"""A synthetic RootsMagic 11 database, built from scratch.

No real ``.rmtree`` file is ever opened by this test suite — the same
rule rmread keeps. The schema below is the RM 11 shape, column for
column, taken from ``rmread``'s schema reference, and the data covers
every one of the nine object types the importer handles.

The tree it builds::

    John Smith (M) ---- Mary Jones (F)      family 1
          |                     |
          +--- Anne Smith (F) ---+             child of family 1

    John Smith has a birth event (with a place, a citation and a
    note), an occupation, and a death event.
    Family 1 has a marriage event.
    The birth event's place has a master record with the same name, so
    the importer has to collapse the two, and the place has a *detail*
    (a site) attached to it.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

#: The RM 11 fact types the fixture uses, by id.
FACT_TYPES: dict[int, str] = {
    1: "Birth",
    2: "Death",
    4: "Burial",
    18: "Census",
    26: "Occupation",
    300: "Marriage",
    999: "Emigrated",
}


#: The ``SortDate`` RootsMagic writes when there is no date at all.
NO_SORT_DATE = 9223372036854775807


def sort_date(
    year: int,
    month: int = 0,
    day: int = 0,
    stop_year: int = 0,
    stop_month: int = 0,
    stop_day: int = 0,
    flag: int = 12,
) -> int:
    """The packed ``SortDate`` value RootsMagic writes for a date.

    RootsMagic does not store ``YYYYMMDD``; it packs the date into a
    64-bit integer so that dates with modifiers sort correctly. The
    layout is the one R. Steven Turley described and Tom Holden
    decoded: the year starts at bit 49, the month at bit 45, the day at
    bit 39, the second date's day, month and year follow, and the
    modifier code is in the lowest ten bits.
    """
    value = (year + 10000) << 49
    value |= (month & 0xF) << 45
    value |= (day & 0x3F) << 39
    if stop_year:
        value |= (stop_year + 10000) << 20
        value |= (stop_month & 0xF) << 16
        value |= (stop_day & 0x3F) << 10
    value |= flag
    return value


SCHEMA = """
CREATE TABLE ConfigTable (
    RecID INTEGER, RecType INTEGER, Title TEXT,
    DataRec BLOB, UTCModDate FLOAT
);
CREATE TABLE PersonTable (
    PersonID INTEGER PRIMARY KEY, UniqueID TEXT, Sex INTEGER,
    ParentID INTEGER, SpouseID INTEGER, Color INTEGER, Relate1 INTEGER,
    Relate2 INTEGER, Flags INTEGER, Living INTEGER, IsPrivate INTEGER,
    Proof INTEGER, Bookmark INTEGER, Note TEXT, UTCModDate FLOAT
);
CREATE TABLE NameTable (
    NameID INTEGER PRIMARY KEY, OwnerID INTEGER, Surname TEXT, Given TEXT,
    Prefix TEXT, Suffix TEXT, Nickname TEXT, NameType INTEGER, Date TEXT,
    SortDate BIGINT, IsPrimary INTEGER, IsPrivate INTEGER, Proof INTEGER,
    Sentence TEXT, Note TEXT, BirthYear INTEGER, DeathYear INTEGER,
    Display INTEGER, Language TEXT, UTCModDate FLOAT
);
CREATE TABLE FamilyTable (
    FamilyID INTEGER PRIMARY KEY, FatherID INTEGER, MotherID INTEGER,
    ChildID INTEGER, HusbOrder INTEGER, WifeOrder INTEGER, IsPrivate INTEGER,
    Proof INTEGER, SpouseLabel INTEGER, FatherLabel INTEGER,
    MotherLabel INTEGER, SpouseLabelStr TEXT, FatherLabelStr TEXT,
    MotherLabelStr TEXT, Note TEXT, UTCModDate FLOAT
);
CREATE TABLE ChildTable (
    RecID INTEGER PRIMARY KEY, ChildID INTEGER, FamilyID INTEGER,
    RelFather INTEGER, RelMother INTEGER, ChildOrder INTEGER,
    IsPrivate INTEGER, ProofFather INTEGER, ProofMother INTEGER,
    Note TEXT, UTCModDate FLOAT
);
CREATE TABLE EventTable (
    EventID INTEGER PRIMARY KEY, EventType INTEGER, OwnerType INTEGER,
    OwnerID INTEGER, FamilyID INTEGER, PlaceID INTEGER, SiteID INTEGER,
    Date TEXT, SortDate BIGINT, IsPrimary INTEGER, IsPrivate INTEGER,
    Proof INTEGER, Status INTEGER, Sentence TEXT, Details TEXT, Note TEXT,
    UTCModDate FLOAT
);
CREATE TABLE PlaceTable (
    PlaceID INTEGER PRIMARY KEY, PlaceType INTEGER, Name TEXT, Abbrev TEXT,
    Normalized TEXT, Latitude INTEGER, Longitude INTEGER,
    LatLongExact INTEGER, MasterID INTEGER, Note TEXT, UTCModDate FLOAT
);
CREATE TABLE FactTypeTable (
    FactTypeID INTEGER PRIMARY KEY, OwnerType INTEGER, Name TEXT,
    Abbrev TEXT, GedcomTag TEXT, UseValue INTEGER, UseDate INTEGER,
    UsePlace INTEGER, Sentence TEXT, Flags INTEGER, UTCModDate FLOAT
);
CREATE TABLE SourceTable (
    SourceID INTEGER PRIMARY KEY, Name TEXT, RefNumber TEXT, ActualText TEXT,
    Comments TEXT, IsPrivate INTEGER, TemplateID INTEGER, Fields BLOB,
    UTCModDate FLOAT
);
CREATE TABLE SourceTemplateTable (
    TemplateID INTEGER PRIMARY KEY, Name TEXT, Description TEXT,
    Favorite INTEGER, Category TEXT, Footnote TEXT, ShortFootnote TEXT,
    Bibliography TEXT, FieldDefs BLOB, UTCModDate FLOAT
);
CREATE TABLE CitationTable (
    CitationID INTEGER PRIMARY KEY, OwnerType INTEGER, SourceID INTEGER,
    OwnerID INTEGER, Quality TEXT, IsPrivate INTEGER, Comments TEXT,
    ActualText TEXT, RefNumber TEXT, CitationName TEXT, Footnote TEXT,
    ShortFootnote TEXT, Bibliography TEXT, Flags INTEGER, Fields BLOB,
    UTCModDate FLOAT
);
CREATE TABLE CitationLinkTable (
    LinkID INTEGER PRIMARY KEY, CitationID INTEGER, OwnerType INTEGER,
    OwnerID INTEGER, SortOrder INTEGER, Quality TEXT, IsPrivate INTEGER,
    Flags INTEGER, UTCModDate FLOAT
);
CREATE TABLE MultimediaTable (
    MediaID INTEGER PRIMARY KEY, MediaType INTEGER, MediaPath TEXT,
    MediaFile TEXT, URL TEXT, Thumbnail BLOB, Caption TEXT, RefNumber TEXT,
    Date TEXT, SortDate BIGINT, Description TEXT, UTCModDate FLOAT
);
CREATE TABLE MediaLinkTable (
    LinkID INTEGER PRIMARY KEY, MediaID INTEGER, OwnerType INTEGER,
    OwnerID INTEGER, IsPrimary INTEGER, Include1 INTEGER, Include2 INTEGER,
    Include3 INTEGER, Include4 INTEGER, SortOrder INTEGER,
    RectLeft INTEGER, RectTop INTEGER, RectRight INTEGER, RectBottom INTEGER,
    Note TEXT, Caption TEXT, RefNumber TEXT, Date TEXT, SortDate BIGINT,
    Description TEXT, UTCModDate FLOAT
);
CREATE TABLE AddressTable (
    AddressID INTEGER PRIMARY KEY, AddressType INTEGER, Name TEXT,
    Street1 TEXT, Street2 TEXT, City TEXT, State TEXT, Zip TEXT,
    Country TEXT, Phone1 TEXT, Phone2 TEXT, Fax TEXT, Email TEXT, URL TEXT,
    Latitude INTEGER, Longitude INTEGER, Note TEXT, UTCModDate FLOAT
);
CREATE TABLE AddressLinkTable (
    LinkID INTEGER PRIMARY KEY, OwnerType INTEGER, AddressID INTEGER,
    OwnerID INTEGER, AddressNum INTEGER, Details TEXT, UTCModDate FLOAT
);
"""


def build_rmtree(
    path: str | Path,
    *,
    parent_only_via_site: bool = False,
    dangling_place: bool = False,
    two_links: bool = False,
    citation_on_source: bool = False,
    citation_on_citation: bool = False,
    citation_without_fields: bool = False,
    no_source_template: bool = False,
    sort_date_range: bool = False,
    unknown_modifier: bool = False,
    unknown_date_code: bool = False,
) -> Path:
    """Write a synthetic RootsMagic database and return its path.

    Parameters
    ----------
    path
        Where to write the file.
    parent_only_via_site
        Whether to write the tree so that the only reference to the
        master place is the *detail's* site. An event that names a
        place detail names the place the detail sits inside only
        through that detail, and the parent place then has to come
        across with it.
    dangling_place
        Whether to write an event that points at a place id the
        database does not hold.
    two_links
        Whether to write John's note as one with two links to two
        addresses rather than one with bold text in it.
    citation_on_source
        Whether to write a citation attached to the source and to
        nothing else. Gramps sources cannot own citations.
    citation_on_citation
        Whether to write a citation attached to another citation and to
        nothing else. Gramps citations cannot own citations either.
    citation_without_fields
        Whether to write a citation that has no detail fields of its
        own, so that every field it is rendered from is on the source.
    no_source_template
        Whether to leave the source pointing at a template that is not
        in the database, so that there is nothing to render a citation
        with.
    sort_date_range
        Whether to write an event whose Date column is empty, so that
        the SortDate alone holds it, and whose SortDate holds a range
        with no second date.
    unknown_modifier
        Whether to write an event and a photograph whose dates carry a
        modifier this importer does not know, in the SortDate rather
        than in the date code.
    unknown_date_code
        Whether to write an event and a photograph whose dates carry a
        modifier this importer does not know, in the date code rather
        than in the SortDate.

    Returns
    -------
    Path
        The path that was written.
    """
    path = Path(path)
    connection = sqlite3.connect(path)
    try:
        connection.executescript(SCHEMA)
        _seed(
            connection,
            parent_only_via_site,
            dangling_place,
            two_links,
            citation_on_source,
            citation_on_citation,
            citation_without_fields,
            no_source_template,
            sort_date_range,
            unknown_modifier,
            unknown_date_code,
        )
        connection.commit()
    finally:
        connection.close()
    return path


def _seed(
    connection: sqlite3.Connection,
    parent_only_via_site: bool = False,
    dangling_place: bool = False,
    two_links: bool = False,
    citation_on_source: bool = False,
    citation_on_citation: bool = False,
    citation_without_fields: bool = False,
    no_source_template: bool = False,
    sort_date_range: bool = False,
    unknown_modifier: bool = False,
    unknown_date_code: bool = False,
) -> None:
    """Fill the database with the tree described in the module docstring."""
    cursor = connection.cursor()

    cursor.execute(
        "INSERT INTO ConfigTable (RecID, RecType, Title, DataRec) VALUES (1, 1, '', ?)",
        (
            b"<Root><Version>11000</Version><STVersion>700</STVersion>"
            b"<UniqueID>FIXTURE-ROOT</UniqueID><RootPerson>1</RootPerson>"
            b"</Root>",
        ),
    )

    for fact_id, name in FACT_TYPES.items():
        cursor.execute(
            "INSERT INTO FactTypeTable (FactTypeID, OwnerType, Name) VALUES (?, 0, ?)",
            (fact_id, name),
        )

    # --- people ---------------------------------------------------------
    # Sex: 0 = male, 1 = female, 2 = unknown.
    # John's note holds two links to two addresses, so that a note with
    # more than one link is exercised end to end.
    john_note = (
        'see <a href="http://one.example/x">one</a> and '
        '<a href="http://two.example/y">two</a>'
        if two_links
        else "John's <b>own</b> note"
    )
    people = [
        # (id, unique id, sex, living, private, note)
        (1, "RM-UUID-1", 0, 0, 0, john_note),
        (2, "RM-UUID-2", 1, 0, 0, ""),
        (3, "RM-UUID-3", 1, 1, 0, ""),
        (4, "RM-UUID-4", 2, 0, 1, "A private person"),
    ]
    for pid, uid, sex, living, private, note in people:
        cursor.execute(
            "INSERT INTO PersonTable "
            "(PersonID, UniqueID, Sex, Living, IsPrivate, Note) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (pid, uid, sex, living, private, note),
        )

    # --- names ----------------------------------------------------------
    # NameType is the name's *kind*, per RM's own lookup: 0 unspecified,
    # 1 AKA, 2 Birth, 3 Immigrant, 4 Maiden, 5 Married, 6 Nickname,
    # 7 Other Spelling. IsPrimary says which row is the primary name.
    # The two are separate facts: Mary's married name is recorded the
    # way RootsMagic records it, as an "unspecified" kind that is not
    # the primary, so a reader that takes NameType 0 to mean "primary"
    # loses it.
    names = [
        (1, 1, "Smith", "John", "", "Sr.", "Johnny", 0, 1),
        (2, 2, "Jones", "Mary", "", "", "", 0, 1),
        (3, 2, "Smith", "Mary", "", "", "", 0, 0),
        (4, 3, "Smith", "Anne", "", "", "Annie", 0, 1),
        (5, 3, "Jones", "Anne", "", "", "", 4, 0),
        (6, 4, "Unknown", "Pat", "", "", "", 0, 1),
    ]
    for row in names:
        cursor.execute(
            "INSERT INTO NameTable "
            "(NameID, OwnerID, Surname, Given, Prefix, Suffix, Nickname, "
            " NameType, IsPrimary) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            row,
        )

    # --- families and children ------------------------------------------
    cursor.execute(
        "INSERT INTO FamilyTable (FamilyID, FatherID, MotherID, ChildID, Note) "
        "VALUES (1, 1, 2, 3, 'The family note')",
    )
    # RelFather and RelMother are RootsMagic's relationship codes, and
    # 0 is Birth — the value RootsMagic writes for an ordinary
    # biological child.
    cursor.execute(
        "INSERT INTO ChildTable "
        "(RecID, ChildID, FamilyID, RelFather, RelMother, ChildOrder) "
        "VALUES (1, 3, 1, 0, 0, 1)",
    )

    # --- places ---------------------------------------------------------
    # Place 1 is the master; place 2 is a duplicate of it with the same
    # name, so the importer has to collapse the two. Place 3 is a place
    # detail — a site inside place 1.
    cursor.execute(
        "INSERT INTO PlaceTable (PlaceID, PlaceType, Name, Abbrev, "
        "Latitude, Longitude, LatLongExact, MasterID) "
        "VALUES (1, 1, 'Bristol, England', 'BRS', 51507000, -272000, 1, 0)",
    )
    cursor.execute(
        "INSERT INTO PlaceTable (PlaceID, PlaceType, Name, MasterID) "
        "VALUES (2, 0, 'Bristol, England', 1)",
    )
    cursor.execute(
        "INSERT INTO PlaceTable (PlaceID, PlaceType, Name, MasterID) "
        "VALUES (3, 2, '12 Bridge Street, Bristol', 1)",
    )

    # --- events ---------------------------------------------------------
    # The place an event names directly, unless the tree is written so
    # that the master place is reached only through the detail, or so
    # that the event points at a place the database does not hold. An
    # event that points at a missing place has no site either, or the
    # site would stand in for the place it names.
    if dangling_place:
        direct_place = 99
        site = 0
    elif parent_only_via_site:
        direct_place = 0
        site = 3
    else:
        direct_place = 2
        site = 3
    # Event 1: John's birth, at the duplicate place 2, with the detail
    # (site) 3 attached.
    cursor.execute(
        "INSERT INTO EventTable (EventID, EventType, OwnerType, OwnerID, "
        "PlaceID, SiteID, Date, SortDate, IsPrimary, Details, Note) "
        "VALUES (1, 1, 0, 1, ?, ?, 'D.+19000101..+00000000..', ?, 1, "
        "'Born at home', 'An <i>event</i> note')",
        (direct_place, site, sort_date(1900, 1, 1)),
    )
    # Event 2: John's occupation, with a range date.
    cursor.execute(
        "INSERT INTO EventTable (EventID, EventType, OwnerType, OwnerID, "
        "Date, SortDate, IsPrimary) VALUES (2, 26, 0, 1, "
        "'DR+19200000..+19300000..', ?, 0)",
        (sort_date(1920, 0, 0, 1930, 0, 0, 15),),
    )
    # Event 3: John's death, before a year.
    cursor.execute(
        "INSERT INTO EventTable (EventID, EventType, OwnerType, OwnerID, "
        "Date, SortDate, IsPrimary) VALUES (3, 2, 0, 1, 'DB+19800000..+00000000..', "
        "?, 1)",
        (sort_date(1980, 0, 0, 0, 0, 0, 0),),
    )
    # Event 4: the family's marriage — a family-owned event.
    cursor.execute(
        "INSERT INTO EventTable (EventID, EventType, OwnerType, OwnerID, "
        "Date, SortDate, IsPrimary, PlaceID) "
        "VALUES (4, 300, 1, 1, 'D.+19250610..+00000000..', ?, 1, ?)",
        (sort_date(1925, 6, 10), 0 if parent_only_via_site else 1),
    )
    # Event 5: a custom RootsMagic fact type, with no Gramps equivalent.
    cursor.execute(
        "INSERT INTO EventTable (EventID, EventType, OwnerType, OwnerID, "
        "Date, SortDate, IsPrimary) VALUES (5, 999, 0, 3, 'D.+19550000..+00000000..', "
        "?, 1)",
        (sort_date(1955),),
    )
    # Event 6: a date RootsMagic could not read, so it kept the words.
    cursor.execute(
        "INSERT INTO EventTable (EventID, EventType, OwnerType, OwnerID, "
        "Date, SortDate, IsPrimary) VALUES (6, 18, 0, 3, "
        "'Tthe first Wednesday after the big fire in 1808', ?, 1)",
        (sort_date(1808),),
    )
    # Event 7: no date at all. RootsMagic leaves the column empty and
    # writes the "no date" value in SortDate, and plenty of real events
    # are like this — an occupation with no years, say.
    cursor.execute(
        "INSERT INTO EventTable (EventID, EventType, OwnerType, OwnerID, "
        "Date, SortDate, IsPrimary) VALUES (7, 26, 0, 3, '', ?, 0)",
        (NO_SORT_DATE,),
    )
    # Event 8: a double-dated year, the way RootsMagic writes 1675/6.
    cursor.execute(
        "INSERT INTO EventTable (EventID, EventType, OwnerType, OwnerID, "
        "Date, SortDate, IsPrimary) VALUES (8, 18, 0, 3, "
        "'D.+16750215/.+00000000/.', ?, 1)",
        (sort_date(1675, 2, 15),),
    )
    # Event 9: a Quaker date, "12da 11mo 1588". The Quaker year began
    # in March, so that is 12 January 1589.
    cursor.execute(
        "INSERT INTO EventTable (EventID, EventType, OwnerType, OwnerID, "
        "Date, SortDate, IsPrimary) VALUES (9, 18, 0, 3, "
        "'Q.+15881112..+00000000..', ?, 1)",
        (sort_date(1589, 1, 12),),
    )
    # Event 10: a quarter date. The month field holds the quarter, so
    # no month may be read out of it.
    cursor.execute(
        "INSERT INTO EventTable (EventID, EventType, OwnerType, OwnerID, "
        "Date, SortDate, IsPrimary) VALUES (10, 18, 0, 3, "
        "'R.+20140100..+00000000..', ?, 1)",
        (sort_date(2014, 1),),
    )
    # Event 11: a day whose month RootsMagic does not have: "13 ??? 1921".
    cursor.execute(
        "INSERT INTO EventTable (EventID, EventType, OwnerType, OwnerID, "
        "Date, SortDate, IsPrimary) VALUES (11, 18, 0, 3, "
        "'D.+19210013..+00000000..', ?, 1)",
        (sort_date(1921, 0, 13),),
    )
    # Event 12: a range whose second end carries a qualifier of its own.
    cursor.execute(
        "INSERT INTO EventTable (EventID, EventType, OwnerType, OwnerID, "
        "Date, SortDate, IsPrimary) VALUES (12, 18, 0, 3, "
        "'DR+18590000..+19550000.A', ?, 1)",
        (sort_date(1859, 0, 0, 1955, 0, 0, 15),),
    )
    if sort_date_range:
        # Event 13: a range whose Date column is empty, so the
        # SortDate alone holds it. RootsMagic leaves the second
        # date's bits empty, and empty bits read back as ten
        # thousand years before the present.
        cursor.execute(
            "INSERT INTO EventTable (EventID, EventType, OwnerType, OwnerID, "
            "Date, SortDate, IsPrimary) VALUES (13, 18, 0, 3, '', ?, 0)",
            (sort_date(1920, 0, 0, 0, 0, 0, 15),),
        )
    if unknown_modifier:
        # Event 14: a date whose modifier this importer does not
        # know. RootsMagic's code for it is not in the importer's
        # table, so the modifier is dropped and the date says so.
        cursor.execute(
            "INSERT INTO EventTable (EventID, EventType, OwnerType, OwnerID, "
            "Date, SortDate, IsPrimary) VALUES (14, 18, 0, 3, '', ?, 0)",
            (sort_date(1900, 5, 1, 0, 0, 0, 33),),
        )
    if unknown_date_code:
        # Event 15: a date whose directional letter this importer
        # does not know. RootsMagic's own vocabulary for the letter
        # is closed, so this is the shape of a code from a
        # RootsMagic the importer has not caught up with.
        cursor.execute(
            "INSERT INTO EventTable (EventID, EventType, OwnerType, OwnerID, "
            "Date, SortDate, IsPrimary) VALUES (15, 18, 0, 3, "
            "'DZ+19000501..+00000000..', ?, 0)",
            (sort_date(1900, 5, 1),),
        )

    # --- sources, citations ---------------------------------------------
    # The source's own detail fields: the master source's author and
    # publisher, in the same blob shape a citation's fields come in.
    # The last value carries RootsMagic markup, so a test can show
    # that a field value comes across as plain text.
    source_fields = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        "<Root><Fields>"
        "<Field><Name>Author</Name><Value>Bristol Parish Office</Value></Field>"
        "<Field><Name>Publication</Name>"
        "<Value>Bristol : City Press, 1851</Value></Field>"
        "<Field><Name>Note</Name>"
        "<Value>a &lt;b&gt;bold&lt;/b&gt; remark</Value></Field>"
        "</Fields></Root>"
    )
    # The source template the source and its citations are rendered
    # with. RootsMagic keeps the formats here — the footnote, the
    # short footnote and the bibliography — and the definitions of the
    # template's fields beside them.
    template_fields = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        "<Root><Fields>"
        "<Field><Name>Author</Name><Type>Name</Type></Field>"
        "<Field><Name>Publication</Name><Type>Text</Type></Field>"
        "<Field><Name>Page</Name><Type>Text</Type></Field>"
        "<Field><Name>AccessDate</Name><Type>Text</Type></Field>"
        "</Fields></Root>"
    )
    if not no_source_template:
        cursor.execute(
            "INSERT INTO SourceTemplateTable (TemplateID, Name, Footnote, "
            "ShortFootnote, Bibliography, FieldDefs) "
            "VALUES (1, 'Parish Register', ?, ?, ?, ?)",
            (
                "[Author], <i>[Publication]</i> <[Page]>",
                "[Author], [Publication]",
                "[Author]. <i>[Publication]</i>.",
                template_fields,
            ),
        )
    cursor.execute(
        "INSERT INTO SourceTable (SourceID, Name, RefNumber, ActualText, "
        "Comments, IsPrivate, TemplateID, Fields) VALUES (1, 'Bristol Parish Register', "
        "'BPR/1/2', 'The transcribed entry', 'Some comments', 0, 1, ?)",
        (source_fields,),
    )
    # The citation's detail fields: the page it was taken from, the
    # date the web page was accessed, and the item in it that was
    # cited. RootsMagic keeps these in a BLOB on the citation row, as
    # XML — and escapes what it writes into them, so a field value
    # holding RootsMagic markup reads back as that markup. The last
    # value carries it, so the test can show that the citation's
    # content note keeps its styling the way every other note does.
    citation_fields = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        "<Root><Fields>"
        "<Field><Name>Page</Name><Value>p. 295</Value></Field>"
        "<Field><Name>AccessDate</Name><Value>12 Feb 2012</Value></Field>"
        "<Field><Name>ItemOfInterest</Name>"
        "<Value>the &lt;b&gt;parish&lt;/b&gt; entry</Value></Field>"
        "</Fields></Root>"
    )
    cursor.execute(
        "INSERT INTO CitationTable (CitationID, OwnerType, SourceID, "
        "RefNumber, ActualText, Comments, CitationName, ShortFootnote, Fields) "
        "VALUES (1, 2, 1, 'folio 12', 'The <b>entry</b> text', 'A comment', "
        "'Bristol 1851', 'fn', ?)",
        (citation_fields,),
    )
    # The citation is attached to John's birth event — the Event bucket
    # of the global link-table enum.
    cursor.execute(
        "INSERT INTO CitationLinkTable (LinkID, CitationID, OwnerType, "
        "OwnerID, SortOrder) VALUES (1, 1, 2, 1, 1)",
    )
    # And to John himself, through one of RootsMagic's out-of-enum
    # person-level owner types.
    cursor.execute(
        "INSERT INTO CitationLinkTable (LinkID, CitationID, OwnerType, "
        "OwnerID, SortOrder) VALUES (2, 1, 7, 1, 1)",
    )
    # A citation with no detail fields of its own: every field it is
    # rendered from is on the source. RootsMagic renders such a
    # citation from the master's fields, and this importer has to do
    # the same.
    if citation_without_fields:
        cursor.execute(
            "INSERT INTO CitationTable (CitationID, OwnerType, SourceID, "
            "CitationName) VALUES (4, 2, 1, 'Bristol 1851, p. 12')"
        )
        cursor.execute(
            "INSERT INTO CitationLinkTable (LinkID, CitationID, OwnerType, "
            "OwnerID, SortOrder) VALUES (4, 4, 2, 1, 2)"
        )
    # A citation attached to the source and to nothing else. Gramps
    # sources cannot own citations, so the attachment cannot come
    # across.
    if citation_on_source:
        cursor.execute(
            "INSERT INTO CitationTable (CitationID, OwnerType, SourceID) "
            "VALUES (2, 3, 1)"
        )
        cursor.execute(
            "INSERT INTO CitationLinkTable (LinkID, CitationID, OwnerType, "
            "OwnerID, SortOrder) VALUES (3, 2, 3, 1, 1)"
        )
    # A citation attached to another citation and to nothing else.
    # Gramps citations cannot own citations either.
    if citation_on_citation:
        cursor.execute(
            "INSERT INTO CitationTable (CitationID, OwnerType, SourceID) "
            "VALUES (3, 4, 1)"
        )
        cursor.execute(
            "INSERT INTO CitationLinkTable (LinkID, CitationID, OwnerType, "
            "OwnerID, SortOrder) VALUES (4, 3, 4, 1, 1)"
        )

    # --- media ----------------------------------------------------------
    cursor.execute(
        "INSERT INTO MultimediaTable (MediaID, MediaType, MediaPath, "
        "MediaFile, URL, Caption, Date, SortDate, Description) "
        "VALUES (1, 1, 'C:/photos/john.jpg', 'john.jpg', '', "
        "'John Smith', 'D.+19000000..+00000000..', ?, 'A portrait of John')",
        (sort_date(1900),),
    )
    cursor.execute(
        "INSERT INTO MediaLinkTable (LinkID, MediaID, OwnerType, OwnerID, "
        "IsPrimary) VALUES (1, 1, 0, 1, 1)",
    )
    # Media 2: a photograph with no date. RootsMagic leaves the date
    # column empty, and the importer has to carry it across as the
    # empty date rather than fall over it.
    cursor.execute(
        "INSERT INTO MultimediaTable (MediaID, MediaType, MediaPath, "
        "MediaFile, URL, Caption, Date, SortDate, Description) "
        "VALUES (2, 1, 'C:/photos/house.jpg', 'house.jpg', '', "
        "'The old house', '', ?, 'The house the family lived in')",
        (NO_SORT_DATE,),
    )
    cursor.execute(
        "INSERT INTO MediaLinkTable (LinkID, MediaID, OwnerType, OwnerID, "
        "IsPrimary) VALUES (2, 2, 0, 2, 1)",
    )
    # Media 3: a photograph whose file was never filled in. Gramps
    # media objects need a path, so this one does not come across, and
    # John must not be left pointing at it.
    cursor.execute(
        "INSERT INTO MultimediaTable (MediaID, MediaType, MediaPath, "
        "MediaFile, URL, Caption, Date, SortDate, Description) "
        "VALUES (3, 1, '', '', '', 'A photograph with no file', '', ?, "
        "'A photograph whose file was never filled in')",
        (NO_SORT_DATE,),
    )
    cursor.execute(
        "INSERT INTO MediaLinkTable (LinkID, MediaID, OwnerType, OwnerID, "
        "IsPrimary) VALUES (3, 3, 0, 1, 1)",
    )
    if unknown_modifier:
        # Media 4: a photograph whose date carries a modifier this
        # importer does not know.
        cursor.execute(
            "INSERT INTO MultimediaTable (MediaID, MediaType, MediaPath, "
            "MediaFile, URL, Caption, Date, SortDate, Description) "
            "VALUES (4, 1, 'C:/photos/church.jpg', 'church.jpg', '', "
            "'The church', '', ?, 'A photograph of the church')",
            (sort_date(1900, 5, 1, 0, 0, 0, 33),),
        )
        cursor.execute(
            "INSERT INTO MediaLinkTable (LinkID, MediaID, OwnerType, "
            "OwnerID, IsPrimary) VALUES (4, 4, 0, 2, 1)",
        )
    if unknown_date_code:
        # Media 5: a photograph whose date carries a directional
        # letter this importer does not know.
        cursor.execute(
            "INSERT INTO MultimediaTable (MediaID, MediaType, MediaPath, "
            "MediaFile, URL, Caption, Date, SortDate, Description) "
            "VALUES (5, 1, 'C:/photos/school.jpg', 'school.jpg', '', "
            "'The school', 'DZ+19000501..+00000000..', ?, "
            "'A photograph of the school')",
            (sort_date(1900, 5, 1),),
        )
        cursor.execute(
            "INSERT INTO MediaLinkTable (LinkID, MediaID, OwnerType, "
            "OwnerID, IsPrimary) VALUES (5, 5, 0, 2, 1)",
        )

    # --- repositories ---------------------------------------------------
    # The address a source points at is the repository, and it
    # carries a note of its own.
    cursor.execute(
        "INSERT INTO AddressTable (AddressID, AddressType, Name, Street1, "
        "City, State, Zip, Country, Phone1, Email, URL, Note) "
        "VALUES (1, 1, 'Bristol Archives', 'Bridge Street', 'Bristol', "
        "'England', 'BS1 4DJ', 'England', '+44 117 000 0000', "
        "'archive@example.org', 'https://example.org/archives', "
        "'A note from the archive')",
    )
    # AddressLinkTable owner type 3 is Source in the global enum.
    cursor.execute(
        "INSERT INTO AddressLinkTable (LinkID, OwnerType, AddressID, "
        "OwnerID) VALUES (1, 3, 1, 1)",
    )


#: RootsMagic ``ChildTable.RelFather`` / ``RelMother`` codes, with the
#: wording RootsMagic gives each one.
RELATION_NAMES: dict[int, str] = {
    0: "Birth",
    1: "Adopted",
    2: "Step",
    3: "Foster",
    4: "Related",
    5: "Guardian",
    6: "Sealed",
    7: "Unknown",
}

#: The mother relation code written for each father relation code.
#:
#: The first child is the ordinary one — Birth to both parents — and
#: the rest pair each father code with a different mother code, so that
#: every code is exercised in both columns and a mapping that mixed the
#: two up would show.
RELATION_PAIRS: dict[int, int] = {
    0: 0,
    1: 5,
    2: 6,
    3: 7,
    4: 4,
    5: 1,
    6: 2,
    7: 3,
}


def build_relation_tree(
    path: str | Path, codes: list[tuple[int, int]] | None = None
) -> Path:
    """A synthetic RootsMagic database with a child of every relation kind.

    One couple — John Smith and Mary Jones — and one child per
    RootsMagic relationship code, so that every step of the translation
    from RootsMagic's relationship vocabulary to Gramps' one is
    exercised against a real tree and not only in a unit test.

    Parameters
    ----------
    path
        Where to write the file.
    codes
        The ``(father code, mother code)`` pairs to write a child for.
        Defaults to one child for every code RootsMagic defines.

    Returns
    -------
    Path
        The path that was written.
    """
    if codes is None:
        codes = [(code, RELATION_PAIRS[code]) for code in sorted(RELATION_PAIRS)]

    path = Path(path)
    connection = sqlite3.connect(path)
    try:
        connection.executescript(SCHEMA)
        _seed_relations(connection, codes)
        connection.commit()
    finally:
        connection.close()
    return path


def _seed_relations(
    connection: sqlite3.Connection, codes: list[tuple[int, int]]
) -> None:
    """Fill the database with one child per RootsMagic relationship code."""
    cursor = connection.cursor()

    cursor.execute(
        "INSERT INTO ConfigTable (RecID, RecType, Title, DataRec) VALUES (1, 1, '', ?)",
        (
            b"<Root><Version>11000</Version><STVersion>700</STVersion>"
            b"<UniqueID>FIXTURE-ROOT</UniqueID><RootPerson>1</RootPerson>"
            b"</Root>",
        ),
    )

    # The couple.
    cursor.execute(
        "INSERT INTO PersonTable (PersonID, UniqueID, Sex, Living, IsPrivate, Note) "
        "VALUES (1, 'RM-UUID-1', 0, 0, 0, '')",
    )
    cursor.execute(
        "INSERT INTO PersonTable (PersonID, UniqueID, Sex, Living, IsPrivate, Note) "
        "VALUES (2, 'RM-UUID-2', 1, 0, 0, '')",
    )
    cursor.execute(
        "INSERT INTO NameTable (NameID, OwnerID, Surname, Given, NameType, IsPrimary) "
        "VALUES (1, 1, 'Smith', 'John', 0, 1)",
    )
    cursor.execute(
        "INSERT INTO NameTable (NameID, OwnerID, Surname, Given, NameType, IsPrimary) "
        "VALUES (2, 2, 'Jones', 'Mary', 0, 1)",
    )
    cursor.execute(
        "INSERT INTO FamilyTable (FamilyID, FatherID, MotherID, ChildID, Note) "
        "VALUES (1, 1, 2, 3, '')",
    )

    # One child per relationship code. The child's name carries the
    # father relation code, so a test can find the child it means.
    for index, (father_code, mother_code) in enumerate(codes):
        child_id = 3 + index
        cursor.execute(
            "INSERT INTO PersonTable (PersonID, UniqueID, Sex, Living, IsPrivate, "
            "Note) VALUES (?, ?, 2, 0, 0, '')",
            (child_id, f"RM-UUID-{child_id}"),
        )
        cursor.execute(
            "INSERT INTO NameTable (NameID, OwnerID, Surname, Given, NameType, "
            "IsPrimary) VALUES (?, ?, 'Smith', ?, 0, 1)",
            (child_id, child_id, f"Child{father_code}"),
        )
        cursor.execute(
            "INSERT INTO ChildTable (RecID, ChildID, FamilyID, RelFather, "
            "RelMother, ChildOrder) VALUES (?, ?, 1, ?, ?, ?)",
            (index + 1, child_id, father_code, mother_code, index + 1),
        )
