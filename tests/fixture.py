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


def build_rmtree(path: str | Path) -> Path:
    """Write a synthetic RootsMagic database and return its path.

    Parameters
    ----------
    path
        Where to write the file.

    Returns
    -------
    Path
        The path that was written.
    """
    path = Path(path)
    connection = sqlite3.connect(path)
    try:
        connection.executescript(SCHEMA)
        _seed(connection)
        connection.commit()
    finally:
        connection.close()
    return path


def _seed(connection: sqlite3.Connection) -> None:
    """Fill the database with the tree described in the module docstring."""
    cursor = connection.cursor()

    cursor.execute(
        "INSERT INTO ConfigTable (RecID, RecType, Title, DataRec) "
        "VALUES (1, 1, '', ?)",
        (
            b"<Root><Version>11000</Version><STVersion>700</STVersion>"
            b"<UniqueID>FIXTURE-ROOT</UniqueID><RootPerson>1</RootPerson>"
            b"</Root>",
        ),
    )

    for fact_id, name in FACT_TYPES.items():
        cursor.execute(
            "INSERT INTO FactTypeTable (FactTypeID, OwnerType, Name) "
            "VALUES (?, 0, ?)",
            (fact_id, name),
        )

    # --- people ---------------------------------------------------------
    # Sex: 0 = male, 1 = female, 2 = unknown.
    people = [
        # (id, unique id, sex, living, private, note)
        (1, "RM-UUID-1", 0, 0, 0, "John's <b>own</b> note"),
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
    # NameType: 0 = birth/primary, 1 = married, 2 = alias, 4 = maiden.
    names = [
        (1, 1, "Smith", "John", "", "Sr.", "Johnny", 0, 1),
        (2, 2, "Jones", "Mary", "", "", "", 0, 1),
        (3, 2, "Smith", "Mary", "", "", "", 1, 0),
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
    cursor.execute(
        "INSERT INTO ChildTable "
        "(RecID, ChildID, FamilyID, RelFather, RelMother, ChildOrder) "
        "VALUES (1, 3, 1, 1, 1, 1)",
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
    # Event 1: John's birth, at the duplicate place 2, with the detail
    # (site) 3 attached.
    cursor.execute(
        "INSERT INTO EventTable (EventID, EventType, OwnerType, OwnerID, "
        "PlaceID, SiteID, Date, SortDate, IsPrimary, Details, Note) "
        "VALUES (1, 1, 0, 1, 2, 3, '1 JAN 1900', 19000101, 1, "
        "'Born at home', 'An <i>event</i> note')",
    )
    # Event 2: John's occupation, with a fuzzy date.
    cursor.execute(
        "INSERT INTO EventTable (EventID, EventType, OwnerType, OwnerID, "
        "Date, SortDate, IsPrimary) VALUES (2, 26, 0, 1, 'BET 1920 AND 1930', "
        "19200000, 0)",
    )
    # Event 3: John's death, before a year.
    cursor.execute(
        "INSERT INTO EventTable (EventID, EventType, OwnerType, OwnerID, "
        "Date, SortDate, IsPrimary) VALUES (3, 2, 0, 1, 'BEF 1980', "
        "19791231, 1)",
    )
    # Event 4: the family's marriage — a family-owned event.
    cursor.execute(
        "INSERT INTO EventTable (EventID, EventType, OwnerType, OwnerID, "
        "Date, SortDate, IsPrimary, PlaceID) "
        "VALUES (4, 300, 1, 1, '10 JUN 1925', 19250610, 1, 1)",
    )
    # Event 5: a custom RootsMagic fact type, with no Gramps equivalent.
    cursor.execute(
        "INSERT INTO EventTable (EventID, EventType, OwnerType, OwnerID, "
        "Date, SortDate, IsPrimary) VALUES (5, 999, 0, 3, '1955', 19550000, 1)",
    )

    # --- sources, citations ---------------------------------------------
    cursor.execute(
        "INSERT INTO SourceTable (SourceID, Name, RefNumber, ActualText, "
        "Comments, IsPrivate) VALUES (1, 'Bristol Parish Register', "
        "'BPR/1/2', 'The transcribed entry', 'Some comments', 0)",
    )
    cursor.execute(
        "INSERT INTO CitationTable (CitationID, OwnerType, SourceID, "
        "RefNumber, ActualText, Comments, ShortFootnote) "
        "VALUES (1, 2, 1, 'folio 12', 'The entry text', 'A comment', 'fn')",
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

    # --- media ----------------------------------------------------------
    cursor.execute(
        "INSERT INTO MultimediaTable (MediaID, MediaType, MediaPath, "
        "MediaFile, URL, Caption, Date, SortDate, Description) "
        "VALUES (1, 1, 'C:/photos/john.jpg', 'john.jpg', '', "
        "'John Smith', '1900', 19000000, 'A portrait of John')",
    )
    cursor.execute(
        "INSERT INTO MediaLinkTable (LinkID, MediaID, OwnerType, OwnerID, "
        "IsPrimary) VALUES (1, 1, 0, 1, 1)",
    )

    # --- repositories ---------------------------------------------------
    cursor.execute(
        "INSERT INTO AddressTable (AddressID, AddressType, Name, Street1, "
        "City, State, Zip, Country, Phone1, Email, URL) "
        "VALUES (1, 1, 'Bristol Archives', 'Bridge Street', 'Bristol', "
        "'England', 'BS1 4DJ', 'England', '+44 117 000 0000', "
        "'archive@example.org', 'https://example.org/archives')",
    )
    # AddressLinkTable owner type 3 is Source in the global enum.
    cursor.execute(
        "INSERT INTO AddressLinkTable (LinkID, OwnerType, AddressID, "
        "OwnerID) VALUES (1, 3, 1, 1)",
    )
