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

"""Read a RootsMagic database into :mod:`rmimport.records` dataclasses.

The RootsMagic file is opened through the vendored ``rmread`` library,
which opens it read-only (``mode=ro`` plus ``PRAGMA query_only``) and
registers RM's ``RMNOCASE`` collation. Nothing here writes.

Every lookup is batched into a single query per table rather than run
per person: a 429-person tree is about 2,100 statements when done
per-person and about 20 when done this way.

The *scope* rules — which records make it into the import — are
deliberate and are stated in :func:`read_tree`.
"""

from __future__ import annotations

import logging
import sqlite3
from collections import defaultdict
from pathlib import Path

from rmread import open_database
from rmread.linktables import CitationLinks, media_owner_map, walk_citation_links

from .records import (
    RELATION_CODES,
    ChildRef,
    CitationRecord,
    EventRecord,
    FamilyRecord,
    MediaRecord,
    NameRecord,
    NoteRecord,
    PersonRecord,
    PlaceRecord,
    RepositoryRecord,
    SourceRecord,
    TemplateRecord,
    Tree,
)
from .rmdate import MOD_OR, MOD_TEXT, TYPE_QUAKER, TYPE_STANDARD, parse_date
from .rmfields import DetailField, FieldsError, page_from, parse_fields
from .rmtemplate import field_types, render

_log = logging.getLogger(".Rm11Import")

#: The global ``*LinkTable`` OwnerType enum, shared by
#: ``CitationLinkTable``, ``MediaLinkTable`` and ``AddressLinkTable``.
OWNER_PERSON = 0
OWNER_FAMILY = 1
OWNER_EVENT = 2
OWNER_SOURCE = 3
OWNER_CITATION = 4

#: Owner kinds the global link-table enum does not cover. RootsMagic
#: carries a place's note and a repository's note inline, the way it
#: carries a person's.
OWNER_PLACE = 5
OWNER_REPOSITORY = 6

#: ``EventTable.OwnerType`` is its own enum, and it is *not* the
#: global link-table enum: 0 = person, 1 = family, 2 = source.
EVENT_OWNER_PERSON = 0
EVENT_OWNER_FAMILY = 1
EVENT_OWNER_SOURCE = 2

#: RootsMagic ``PlaceTable.PlaceType`` — the kind of place row.
PLACE_TYPE_PLACE = 0
PLACE_TYPE_MASTER = 1
PLACE_TYPE_DETAIL = 2

#: RootsMagic stores coordinates as fixed-point integers, scaled by
#: ten million. ``Latitude`` 51,507,400 is 51.5074 degrees north.
COORDINATE_SCALE = 10_000_000.0

#: RootsMagic note-bearing column → Gramps note type name.
#:
#: The names are Gramps' own English strings, spelled exactly as
#: ``gramps/gen/lib/notetype.py`` spells them. Gramps matches a note
#: type case-sensitively against that map, so a name that is not in it
#: arrives as a *custom* type instead of the built-in one.
#:
#: ``ActualText`` is the researcher's verbatim transcription — of the
#: source for ``SourceTable``, of the specific citation for
#: ``CitationTable``. Gramps' own type for both is "Source text".
#:
#: A RootsMagic address becomes a Gramps repository — it is the
#: repository that holds a source — so the note on it is a repository
#: note and not a place note.
NOTE_TYPES: dict[str, str] = {
    "PersonTable.Note": "Person Note",
    "EventTable.Note": "Event Note",
    "FamilyTable.Note": "Family Note",
    "PlaceTable.Note": "Place Note",
    "AddressTable.Note": "Repository Note",
    "SourceTable.Comments": "Source Note",
    "SourceTable.ActualText": "Source text",
    "CitationTable.Comments": "Citation",
    "CitationTable.ActualText": "Source text",
}

#: The Gramps note type for the notes that carry the rest of what a
#: RootsMagic citation holds: the label RootsMagic shows for it, the
#: detail fields its source template asks for, the footnote RootsMagic
#: renders from them, and its reference number.
CITATION_CONTENT_NOTE = "Citation"

#: The Gramps note type for a source's rendered bibliography entry.
#:
#: The bibliography is the source's own entry in a report's list of
#: sources, so it hangs off the source rather than off any one
#: citation of it.
SOURCE_BIBLIOGRAPHY_NOTE = "Source Note"


class _Notes:
    """Collects inline notes and dedups them by ``(type, text)``.

    RootsMagic has no note table — a note lives inline on its owner.
    The same words can sit on several owners, and the *type* is part of
    a note's identity: "Only father" as a ``Citation`` and as a
    ``Source text`` are two different notes in Gramps, and must not
    collapse into one.
    """

    def __init__(self) -> None:
        self._by_key: dict[tuple[str, str], NoteRecord] = {}

    def add(self, owner_type: int, owner_id: int, note_type: str, text: str) -> None:
        """Attach ``text`` to an owner, creating the note if it is new."""
        if not text or not text.strip():
            return
        key = (note_type, text.strip())
        existing = self._by_key.get(key)
        if existing is None:
            self._by_key[key] = NoteRecord(
                note_type=note_type, text=text.strip(), owners=((owner_type, owner_id),)
            )
        elif (owner_type, owner_id) not in existing.owners:
            self._by_key[key] = NoteRecord(
                note_type=existing.note_type,
                text=existing.text,
                owners=existing.owners + ((owner_type, owner_id),),
            )

    def records(self) -> tuple[NoteRecord, ...]:
        """The unique notes, in first-seen order."""
        return tuple(self._by_key.values())


def _fetch(con: sqlite3.Connection, sql: str, params: list | None = None):
    """Run a query, tolerating a table that is not in this schema.

    A RootsMagic database that predates a table should not abort the
    whole import; the caller treats the empty result as "nothing there".
    """
    try:
        return con.execute(sql, params or []).fetchall()
    except sqlite3.OperationalError as exc:
        _log.warning("skipping query (%s): %s", sql.split("FROM")[-1].strip(), exc)
        return []


def read_tree(rmtree_path: str | Path) -> Tree:
    """Read a RootsMagic database into a :class:`~rmimport.records.Tree`.

    Parameters
    ----------
    rmtree_path
        Path to the RootsMagic ``.rmtree`` file.

    Returns
    -------
    Tree
        Everything the import needs.

    Raises
    ------
    rmread.SchemaError
        If the file is not a RootsMagic database.
    FileNotFoundError
        If the path does not exist.

    Scope
    -----
    * **People, families, events** — all of them.
    * **Places** — those an imported event refers to, plus the master
      record behind each of those. RM's master places are canonical
      duplicates, not a hierarchy, so they are brought along to give
      the title a canonical spelling rather than to be displayed. A
      place *detail* brings the place it sits inside with it, whether
      or not an event names that place.
    * **Citations and sources** — all of them. A citation no owner
      points at is still research the researcher did, so it is
      imported and reported rather than dropped.
    * **Media** — all of them, for the same reason.
    * **Repositories** — the addresses a *source* points at. RootsMagic
      has no repository entity; an address that a source cites is the
      repository. Addresses attached to a person are that person's own
      address, not a repository, and are counted as not imported.
    """
    db = open_database(str(rmtree_path))
    try:
        con = db.con
        notes = _Notes()
        dropped: dict[str, int] = defaultdict(int)

        fact_types = _load_fact_types(con)

        templates = _load_templates(con)
        people = _load_people(con, notes)
        events = _load_events(con, fact_types, notes, dropped)
        families = _load_families(con, notes, dropped)
        places = _load_places(con, events, notes, dropped)
        sources = _load_sources(con, notes, dropped, templates)
        citations = _load_citations(con, notes, dropped, sources, templates)
        media = _load_media(con, dropped)
        repositories = _load_repositories(con, notes, dropped)

        _attach_citations(con, people, families, events, sources, citations, dropped)
        _attach_media(con, people, families, events, sources, citations, media)
        _attach_repository_ids(con, sources, repositories)

        _count_orphans(people, families, events, sources, citations, media, dropped)

        return Tree(
            rm_version=getattr(db, "version", 0) or 0,
            people=tuple(people),
            families=tuple(families),
            events=tuple(events),
            places=tuple(places),
            sources=tuple(sources),
            citations=tuple(citations),
            media=tuple(media),
            repositories=tuple(repositories),
            notes=notes.records(),
            fact_types=fact_types,
            dropped=dict(dropped),
        )
    finally:
        db.close()


# --- fact types ------------------------------------------------------------


def _load_fact_types(con: sqlite3.Connection) -> dict[int, str]:
    """``FactTypeTable`` — the event-type id → display name map."""
    rows = _fetch(con, "SELECT FactTypeID, Name FROM FactTypeTable ORDER BY FactTypeID")
    return {r["FactTypeID"]: (r["Name"] or f"Unknown({r['FactTypeID']})") for r in rows}


# --- people ----------------------------------------------------------------


def _load_people(con: sqlite3.Connection, notes: _Notes) -> list[PersonRecord]:
    """Every person, with their names, events and family links."""
    person_rows = _fetch(
        con,
        "SELECT PersonID, UniqueID, Sex, IsPrivate, Living, Note "
        "FROM PersonTable ORDER BY PersonID",
    )
    if not person_rows:
        return []

    pids = [r["PersonID"] for r in person_rows]
    scope = ",".join("?" for _ in pids)
    names_by_pid = _load_names(con, pids, scope)
    events_by_pid = _load_person_event_ids(con, pids, scope)
    fams_as_parent = _load_families_as_parent(con, pids, scope)
    fams_as_child = _load_families_as_child(con, pids, scope)

    out: list[PersonRecord] = []
    for row in person_rows:
        pid = row["PersonID"]
        primary, alts = names_by_pid.get(pid, (None, ()))
        if primary is None:
            # A person with no NameType=0 row — rare in RM, but
            # imported and unreconciled records do it. An empty name
            # keeps the record addressable.
            primary = NameRecord()
        note_text = row["Note"] or ""
        if note_text:
            notes.add(OWNER_PERSON, pid, NOTE_TYPES["PersonTable.Note"], note_text)
        sex = row["Sex"] if row["Sex"] is not None else 2
        out.append(
            PersonRecord(
                person_id=pid,
                unique_id=row["UniqueID"] or "",
                sex=sex,
                is_private=bool(row["IsPrivate"]),
                living=bool(row["Living"]),
                primary_name=primary,
                alt_names=alts,
                event_ids=events_by_pid.get(pid, ()),
                parent_family_ids=fams_as_child.get(pid, ()),
                child_family_ids=fams_as_parent.get(pid, ()),
                note_text=note_text,
            )
        )
    return out


def _load_names(
    con: sqlite3.Connection, pids: list[int], scope: str
) -> dict[int, tuple[NameRecord, tuple[NameRecord, ...]]]:
    """One query for every person's names.

    Returns ``{PersonID: (primary, alt_names)}``.

    RootsMagic keeps two separate facts in ``NameTable`` and they are
    not the same thing. ``IsPrimary`` says *which row* is the person's
    primary name; ``NameType`` says what *kind* of name the row is.
    A row is not primary because its NameType is 0 — 0 is
    "unspecified" — so a person with two such rows has a primary name
    and an alternate one, and neither is lost.

    The rule for the primary is ``rmread``'s, so the two tools never
    disagree about which name is the primary: among the rows whose
    ``IsPrimary`` is recorded, the flagged one wins, and the earliest
    by ``SortDate`` and then ``NameID`` takes the rest. A row whose
    ``IsPrimary`` is NULL is never promoted, because "not recorded" is
    not "yes". Every row that is not the primary is an alternate name,
    whatever its NameType says.
    """
    rows = _fetch(
        con,
        f"SELECT NameID, OwnerID, Surname, Given, Prefix, Suffix, Nickname, "
        f"NameType, IsPrimary, SortDate FROM NameTable WHERE OwnerID IN ({scope}) "
        f"ORDER BY OwnerID, SortDate, NameID",
        list(pids),
    )

    by_pid: dict[int, list] = defaultdict(list)
    for row in rows:
        by_pid[row["OwnerID"]].append(row)

    primary: dict[int, NameRecord] = {}
    alts: dict[int, list[NameRecord]] = {}
    for pid, pid_rows in by_pid.items():
        chosen = _primary_name_row(pid_rows)
        for row in pid_rows:
            rec = NameRecord(
                surname=row["Surname"] or "",
                given=row["Given"] or "",
                prefix=row["Prefix"] or "",
                suffix=row["Suffix"] or "",
                nickname=row["Nickname"] or "",
                name_type=row["NameType"] or 0,
                is_primary=bool(row["IsPrimary"]),
            )
            if chosen is not None and row["NameID"] == chosen["NameID"]:
                primary[pid] = rec
            else:
                alts.setdefault(pid, []).append(rec)
    return {pid: (primary.get(pid), tuple(alts.get(pid, ()))) for pid in by_pid}


def _primary_name_row(rows: list) -> object | None:
    """The row to treat as the person's primary name, or ``None``.

    RootsMagic flags the primary name with ``IsPrimary = 1``. A person
    whose rows are all flagged 0 keeps the earliest of them, so that no
    name is dropped. A row whose ``IsPrimary`` is NULL is never
    promoted: "not recorded" is not "yes", and a person whose every
    row is NULL has no primary name at all.
    """
    candidates = [row for row in rows if row["IsPrimary"] is not None]
    if not candidates:
        return None
    return min(
        candidates,
        key=lambda row: (
            0 if row["IsPrimary"] == 1 else 1,
            row["SortDate"] or 0,
            row["NameID"] or 0,
        ),
    )


def _load_person_event_ids(
    con: sqlite3.Connection, pids: list[int], scope: str
) -> dict[int, tuple[int, ...]]:
    """The ``EventID``s each person owns."""
    rows = _fetch(
        con,
        f"SELECT OwnerID, EventID FROM EventTable "
        f"WHERE OwnerType = 0 AND OwnerID IN ({scope}) "
        f"ORDER BY OwnerID, SortDate, EventType, EventID",
        list(pids),
    )
    by_pid: dict[int, list[int]] = defaultdict(list)
    for row in rows:
        by_pid[row["OwnerID"]].append(row["EventID"])
    return {pid: tuple(ids) for pid, ids in by_pid.items()}


def _load_families_as_parent(
    con: sqlite3.Connection, pids: list[int], scope: str
) -> dict[int, tuple[int, ...]]:
    """The families each person is a *parent* in.

    RM stores the two spouses on the family row itself
    (``FamilyTable.FatherID`` / ``MotherID``). This is the co-parent
    walk, not the "parents of" walk.
    """
    rows = _fetch(
        con,
        f"SELECT FatherID, MotherID, FamilyID FROM FamilyTable "
        f"WHERE FatherID IN ({scope}) OR MotherID IN ({scope}) ORDER BY FamilyID",
        [*pids, *pids],
    )
    by_pid: dict[int, set[int]] = defaultdict(set)
    for row in rows:
        for pid in (row["FatherID"], row["MotherID"]):
            if pid:
                by_pid[pid].add(row["FamilyID"])
    return {pid: tuple(sorted(ids)) for pid, ids in by_pid.items()}


def _load_families_as_child(
    con: sqlite3.Connection, pids: list[int], scope: str
) -> dict[int, tuple[int, ...]]:
    """The families each person is a *child* of.

    ``ChildTable`` is the authoritative child→family link.
    """
    rows = _fetch(
        con,
        f"SELECT ChildID, FamilyID FROM ChildTable WHERE ChildID IN ({scope}) "
        f"ORDER BY FamilyID",
        list(pids),
    )
    by_pid: dict[int, set[int]] = defaultdict(set)
    for row in rows:
        if row["ChildID"]:
            by_pid[row["ChildID"]].add(row["FamilyID"])
    return {pid: tuple(sorted(ids)) for pid, ids in by_pid.items()}


# --- events ----------------------------------------------------------------


def _load_events(
    con: sqlite3.Connection,
    fact_types: dict[int, str],
    notes: _Notes,
    dropped: dict[str, int],
) -> list[EventRecord]:
    """Every event, whoever owns it.

    ``EventTable.OwnerType`` is its own enum — 0 = person, 1 = family,
    2 = source — and is *not* the global link-table enum.
    """
    rows = _fetch(
        con,
        "SELECT EventID, EventType, Date, SortDate, PlaceID, SiteID, IsPrimary, "
        "Details, Note, OwnerType, OwnerID FROM EventTable "
        "ORDER BY SortDate, EventType, EventID",
    )

    out: list[EventRecord] = []
    for row in rows:
        note_text = row["Note"] or ""
        if note_text:
            notes.add(
                OWNER_EVENT, row["EventID"], NOTE_TYPES["EventTable.Note"], note_text
            )

        date = parse_date(row["Date"] or "", row["SortDate"] or 0)
        if date.modifier == MOD_TEXT:
            dropped["dates_unreadable"] += 1
        elif date.quarter:
            # Gramps has no quarter, so only the year of such a date
            # comes across; the quarter stays in the text.
            dropped["quarter_dates"] += 1
        elif date.prefix not in (TYPE_STANDARD, TYPE_QUAKER):
            # A date of a kind this importer does not know. The date
            # itself still comes across; what is lost is what the kind
            # meant, so it is counted rather than hidden.
            dropped["unknown_date_kind"] += 1
        if date.modifier == MOD_OR:
            dropped["conflicting_dates"] += 1
        if date.stop_qualifier:
            # The second end of a range can carry a qualifier of its
            # own, and Gramps holds one qualifier for a whole date. The
            # word stays in the text, so it is counted rather than lost.
            dropped["range_end_qualifier"] += 1
        if date.unknown_modifier:
            # A modifier this importer does not know. The date comes
            # across; what is lost is the modifier, so it is counted
            # rather than hidden.
            dropped["unknown_date_modifier"] += 1

        out.append(
            EventRecord(
                event_id=row["EventID"],
                event_type=row["EventType"] or 0,
                event_type_name=fact_types.get(
                    row["EventType"], f"Unknown({row['EventType']})"
                ),
                date=date,
                sort_date=row["SortDate"] or 0,
                place_id=row["PlaceID"] or 0,
                site_id=row["SiteID"] or 0,
                is_primary=bool(row["IsPrimary"]),
                description=row["Details"] or "",
                note_text=note_text,
                owner_type=row["OwnerType"] if row["OwnerType"] is not None else 0,
                owner_id=row["OwnerID"] or 0,
            )
        )
    return out


# --- families --------------------------------------------------------------


def _load_families(
    con: sqlite3.Connection, notes: _Notes, dropped: dict[str, int]
) -> list[FamilyRecord]:
    """Every family, with its children."""
    rows = _fetch(
        con,
        "SELECT FamilyID, FatherID, MotherID, Note FROM FamilyTable ORDER BY FamilyID",
    )
    if not rows:
        return []

    fids = [r["FamilyID"] for r in rows]
    children_by_fid = _load_children(con, fids, dropped)
    events_by_fid = _load_family_event_ids(con, fids)

    out: list[FamilyRecord] = []
    for row in rows:
        fid = row["FamilyID"]
        note_text = row["Note"] or ""
        if note_text:
            notes.add(OWNER_FAMILY, fid, NOTE_TYPES["FamilyTable.Note"], note_text)
        out.append(
            FamilyRecord(
                family_id=fid,
                father_id=row["FatherID"] or 0,
                mother_id=row["MotherID"] or 0,
                children=children_by_fid.get(fid, ()),
                event_ids=events_by_fid.get(fid, ()),
                note_text=note_text,
            )
        )
    return out


def _load_family_event_ids(
    con: sqlite3.Connection, fids: list[int]
) -> dict[int, tuple[int, ...]]:
    """The ``EventID``s each family owns.

    ``EventTable``'s own ``FamilyID`` column is not authoritative — it
    was zero in every row of a real RM 11 tree. The reliable walk is
    ``OwnerType = 1 AND OwnerID = family_id``.
    """
    if not fids:
        return {}
    scope = ",".join("?" for _ in fids)
    rows = _fetch(
        con,
        f"SELECT EventID, OwnerID FROM EventTable "
        f"WHERE OwnerType = 1 AND OwnerID IN ({scope}) "
        f"ORDER BY OwnerID, SortDate, EventID",
        list(fids),
    )
    by_fid: dict[int, list[int]] = defaultdict(list)
    for row in rows:
        by_fid[row["OwnerID"]].append(row["EventID"])
    return {fid: tuple(ids) for fid, ids in by_fid.items()}


def _load_children(
    con: sqlite3.Connection, fids: list[int], dropped: dict[str, int]
) -> dict[int, tuple[ChildRef, ...]]:
    """The children of each family, in RootsMagic's sibling order.

    ``ChildOrder`` is RM's sibling position, not birth order.

    ``RelFather`` and ``RelMother`` are RootsMagic's relationship
    codes — 0 = Birth, 1 = Adopted and so on — and they are carried
    through as they are. A code this importer does not recognise is
    counted, so that the import report says how many there were rather
    than the number quietly differing from what RootsMagic holds.
    """
    if not fids:
        return {}
    scope = ",".join("?" for _ in fids)
    rows = _fetch(
        con,
        f"SELECT FamilyID, ChildID, ChildOrder, RelFather, RelMother "
        f"FROM ChildTable WHERE FamilyID IN ({scope}) "
        f"ORDER BY FamilyID, ChildOrder, ChildID",
        list(fids),
    )
    by_fid: dict[int, list[ChildRef]] = defaultdict(list)
    for row in rows:
        # A relation RootsMagic left empty is its own default, Birth:
        # Birth is the first code and the one it writes for an
        # ordinary biological child.
        rel_father = row["RelFather"] or 0
        rel_mother = row["RelMother"] or 0
        for code in (rel_father, rel_mother):
            if code not in RELATION_CODES:
                dropped["unknown_relation_codes"] += 1
        by_fid[row["FamilyID"]].append(
            ChildRef(
                child_id=row["ChildID"] or 0,
                child_order=row["ChildOrder"] or 0,
                rel_father=rel_father,
                rel_mother=rel_mother,
            )
        )
    return {fid: tuple(items) for fid, items in by_fid.items()}


# --- places ----------------------------------------------------------------


def _load_places(
    con: sqlite3.Connection,
    events: list[EventRecord],
    notes: _Notes,
    dropped: dict[str, int],
) -> list[PlaceRecord]:
    """The places an imported event refers to, plus their masters.

    RootsMagic's ``PlaceTable`` holds three kinds of row, told apart by
    ``PlaceType``:

    ``0``
        A place associated with records — the ordinary case.
    ``1``
        A *master* place: the canonical record behind a name. Several
        places may point at one master, and the master itself is
        usually the row an event refers to.
    ``2``
        A *place detail*: a site inside a place ("12 High Street" in
        "Bristol"). Its ``MasterID`` points at the place it belongs to.

    So ``MasterID`` means two different things depending on the row's
    type, and the loader reads the type first.

    A place whose master carries the same name is the same place, and
    is resolved to the master rather than imported a second time.
    RootsMagic's own coordinate storage is a fixed-point integer
    scaled by ten million, so ``Latitude`` is divided by 10,000,000 to
    get decimal degrees.

    A place detail brings the place it sits inside with it, whether or
    not an event names that place. The detail is a site inside the
    place, and Gramps records that with a place reference from the
    detail to its parent — so a parent no event names would otherwise
    be left out of the tree, and the detail would arrive with no
    parent at all.
    """
    referenced: set[int] = set()
    for event in events:
        if event.place_id:
            referenced.add(event.place_id)
        if event.site_id:
            referenced.add(event.site_id)
    if not referenced:
        return []

    rows = _load_place_rows(con, referenced)

    # Pull in every master and parent these rows name, following the
    # chain until it stops.
    pending = {r["MasterID"] for r in rows.values() if r["MasterID"]} - set(rows)
    while pending:
        more = _load_place_rows(con, pending)
        rows.update(more)
        pending = {r["MasterID"] for r in more.values() if r["MasterID"]} - set(rows)

    # Resolve each place to the one that will actually be imported.
    canonical: dict[int, int] = {}
    for place_id, row in rows.items():
        master_id = row["MasterID"] or 0
        if row["PlaceType"] == PLACE_TYPE_DETAIL:
            # A detail keeps its own identity; its master is its parent.
            canonical[place_id] = place_id
        elif (
            master_id
            and master_id in rows
            and _same_name(row["Name"], rows[master_id]["Name"])
        ):
            canonical[place_id] = master_id
        else:
            canonical[place_id] = place_id

    # Point the events at the places that will be imported.
    events[:] = [
        _replace(
            e,
            place_id=canonical.get(e.place_id, e.place_id),
            site_id=canonical.get(e.site_id, e.site_id),
        )
        for e in events
    ]

    # A place the tree refers to but the database does not hold has
    # no canonical form, so it is looked up the same way as above: it
    # stays as it is, and the reference goes nowhere.
    keep = {canonical.get(e.place_id, e.place_id) for e in events if e.place_id} | {
        canonical.get(e.site_id, e.site_id) for e in events if e.site_id
    }
    keep = _with_parent_places(keep, rows, canonical)

    out: list[PlaceRecord] = []
    for place_id in sorted(keep):
        row = rows.get(place_id)
        if row is None:
            # The tree points at a place the database does not hold, so
            # the reference goes nowhere. Counted rather than lost.
            dropped["missing_places"] += 1
            continue
        note_text = row["Note"] or ""
        if note_text:
            notes.add(OWNER_PLACE, place_id, NOTE_TYPES["PlaceTable.Note"], note_text)
        parent = 0
        if row["PlaceType"] == PLACE_TYPE_DETAIL and row["MasterID"]:
            parent = canonical.get(row["MasterID"], row["MasterID"])
        out.append(
            PlaceRecord(
                place_id=place_id,
                name=row["Name"] or "",
                abbrev=row["Abbrev"] or "",
                place_type=row["PlaceType"] or 0,
                master_id=row["MasterID"] or 0,
                latitude=(row["Latitude"] or 0) / COORDINATE_SCALE,
                longitude=(row["Longitude"] or 0) / COORDINATE_SCALE,
                latlong_exact=bool(row["LatLongExact"]),
                note_text=note_text,
                parent_place_id=parent,
            )
        )
    return out


def _with_parent_places(
    keep: set[int], rows: dict[int, sqlite3.Row], canonical: dict[int, int]
) -> set[int]:
    """The places to import, plus the parent of every place detail.

    A place detail is a site inside a place, and RootsMagic records
    the place it belongs to as the detail's master. Gramps records the
    same idea as a place reference from the detail to its parent, so
    the parent has to come across as well: a parent no event names
    would otherwise be left out of the tree, and the detail would
    arrive with no parent.

    The parent is the canonical form of the master, so a detail whose
    master duplicates another place ends up enclosed by the place that
    is actually imported.
    """
    out = set(keep)
    pending = list(out)
    while pending:
        row = rows.get(pending.pop())
        if row is None:
            continue
        if row["PlaceType"] != PLACE_TYPE_DETAIL or not row["MasterID"]:
            continue
        parent = canonical.get(row["MasterID"], row["MasterID"])
        if parent and parent not in out:
            out.add(parent)
            pending.append(parent)
    return out


def _load_place_rows(
    con: sqlite3.Connection, place_ids: set[int]
) -> dict[int, sqlite3.Row]:
    """The ``PlaceTable`` rows for a set of place ids."""
    if not place_ids:
        return {}
    placeholders = ",".join("?" for _ in place_ids)
    rows = _fetch(
        con,
        f"SELECT PlaceID, Name, Abbrev, PlaceType, MasterID, Latitude, "
        f"Longitude, LatLongExact, Note FROM PlaceTable "
        f"WHERE PlaceID IN ({placeholders}) ORDER BY PlaceID",
        list(place_ids),
    )
    return {r["PlaceID"]: r for r in rows}


def _same_name(left: str | None, right: str | None) -> bool:
    """Whether two RootsMagic place names are the same name.

    RootsMagic collates place names case- and accent-insensitively;
    this compares the same way, loosely enough that "St Louis" and
    "St. Louis" still count as the same name.
    """

    def _fold(value: str | None) -> str:
        return " ".join((value or "").casefold().split())

    return bool(_fold(left)) and _fold(left) == _fold(right)


# --- sources / citations ---------------------------------------------------


def _load_templates(con: sqlite3.Connection) -> dict[int, TemplateRecord]:
    """``SourceTemplateTable`` — the formats a citation is rendered with.

    A tree with no source templates has no rendering to work from,
    and the citations in it are counted as having no rendered text.
    """
    rows = _fetch(con, "SELECT * FROM SourceTemplateTable ORDER BY TemplateID")
    out: dict[int, TemplateRecord] = {}
    for row in rows:
        template_id = int(_column(row, "TemplateID", 0) or 0)
        out[template_id] = TemplateRecord(
            template_id=template_id,
            name=_text(row, "Name"),
            footnote=_text(row, "Footnote"),
            short_footnote=_text(row, "ShortFootnote"),
            bibliography=_text(row, "Bibliography"),
            field_types=field_types(_column(row, "FieldDefs", None)),
        )
    return out


def _load_sources(
    con: sqlite3.Connection,
    notes: _Notes,
    dropped: dict[str, int],
    templates: dict[int, TemplateRecord],
) -> list[SourceRecord]:
    """Every source, and the detail fields it holds.

    A RootsMagic source keeps the master source's own fields — the
    author, the publisher, the date of publication — in a blob
    of the same shape a citation's detail fields come in.

    ``SELECT *`` rather than a named column list: RootsMagic's source
    table has carried different columns over the years, and a tree
    with a column this importer does not know about should still be
    read.
    """
    rows = _fetch(con, "SELECT * FROM SourceTable ORDER BY SourceID")
    out: list[SourceRecord] = []
    for row in rows:
        source_id = int(_column(row, "SourceID", 0) or 0)
        template_id = int(_column(row, "TemplateID", 0) or 0)

        comments = _text(row, "Comments")
        actual = _text(row, "ActualText")
        if comments:
            notes.add(
                OWNER_SOURCE,
                source_id,
                NOTE_TYPES["SourceTable.Comments"],
                comments,
            )
        if actual:
            notes.add(
                OWNER_SOURCE,
                source_id,
                NOTE_TYPES["SourceTable.ActualText"],
                actual,
            )

        details, unreadable = _detail_fields(
            _column(row, "Fields", None), "source", source_id, dropped
        )
        if unreadable:
            notes.add(
                OWNER_SOURCE,
                source_id,
                NOTE_TYPES["SourceTable.Comments"],
                f"Detail fields, as RootsMagic wrote them: {unreadable}",
            )

        # The bibliography is the source's own entry in a report's
        # list of sources, so it hangs off the source rather than off
        # any one citation of it.
        template = templates.get(template_id)
        if template is not None and template.bibliography:
            rendered = render(
                template.bibliography,
                _field_map(details),
                template.field_types,
            )
            if rendered:
                notes.add(
                    OWNER_SOURCE,
                    source_id,
                    SOURCE_BIBLIOGRAPHY_NOTE,
                    f"Bibliography: {rendered}",
                )

        out.append(
            SourceRecord(
                source_id=source_id,
                name=_text(row, "Name"),
                ref_number=_text(row, "RefNumber"),
                template_id=template_id,
                actual_text=actual,
                comments=comments,
                details=details,
                is_private=bool(_column(row, "IsPrivate", 0)),
            )
        )
    return out


def _load_citations(
    con: sqlite3.Connection,
    notes: _Notes,
    dropped: dict[str, int],
    sources: list[SourceRecord],
    templates: dict[int, TemplateRecord],
) -> list[CitationRecord]:
    """Every citation, and everything it holds.

    A RootsMagic citation carries more than Gramps has a field for:
    the label RootsMagic shows for it in its own list, the detail
    fields its source template asks for, the footnote RootsMagic
    renders from them, and its reference number. All of that goes
    into notes on the citation, so none of it is lost.

    RootsMagic renders the footnote and the short footnote from the
    source's fields and the citation's own, through the source
    template. Where RootsMagic stored its own rendering, that is the
    wording the researcher sees and it is kept as it is; where it
    stored nothing, the rendering is worked out here.
    """
    sources_by_id = {source.source_id: source for source in sources}
    # ``SELECT *`` rather than a named column list: RootsMagic's
    # citation table has carried different columns over the years, and
    # a tree with a column this importer does not know about should
    # still be read.
    rows = _fetch(con, "SELECT * FROM CitationTable ORDER BY CitationID")
    out: list[CitationRecord] = []
    for row in rows:
        citation_id = int(_column(row, "CitationID", 0) or 0)
        source_id = int(_column(row, "SourceID", 0) or 0)

        comments = _text(row, "Comments")
        actual = _text(row, "ActualText")

        details, unreadable = _detail_fields(
            _column(row, "Fields", None), "citation", citation_id, dropped
        )

        citation_name = _text(row, "CitationName")
        ref_number = _text(row, "RefNumber")
        short_footnote = _text(row, "ShortFootnote")
        footnote = _text(row, "Footnote")
        bibliography = _text(row, "Bibliography")
        quality = _text(row, "Quality")

        source = sources_by_id.get(source_id)
        template = templates.get(source.template_id) if source is not None else None
        if template is not None:
            fields = _citation_fields(source, details)
            if not footnote:
                footnote = render(template.footnote, fields, template.field_types)
            if not short_footnote:
                short_footnote = render(
                    template.short_footnote, fields, template.field_types
                )
        if source is not None and not footnote:
            # Neither RootsMagic's own rendering nor one of ours: the
            # citation's text is not in the tree, and the report says
            # so rather than leaving it quietly missing. A citation
            # whose source is missing is not counted here: it does not
            # come across at all, and the report says that instead.
            dropped["citations_without_rendered_text"] += 1

        # The rendered citation goes on first: it is the note that
        # carries RootsMagic's styling, so it is the one a researcher
        # meets first.
        content = _citation_notes(
            citation_name=citation_name,
            details=details,
            ref_number=ref_number,
            quality=quality,
            short_footnote=short_footnote,
            footnote=footnote,
            bibliography=bibliography,
            unreadable=unreadable,
        )
        for text in content:
            notes.add(OWNER_CITATION, citation_id, CITATION_CONTENT_NOTE, text)

        if comments:
            notes.add(
                OWNER_CITATION,
                citation_id,
                NOTE_TYPES["CitationTable.Comments"],
                comments,
            )
        if actual:
            notes.add(
                OWNER_CITATION,
                citation_id,
                NOTE_TYPES["CitationTable.ActualText"],
                actual,
            )

        # RootsMagic keeps the page in the citation's detail fields.
        # The Detail Ref# is a different thing, and only stands in for
        # the page on a tree whose template has no page field at all.
        page = page_from(details) or ref_number.strip()

        out.append(
            CitationRecord(
                citation_id=citation_id,
                source_id=source_id,
                ref_number=ref_number,
                page=page,
                actual_text=actual,
                comments=comments,
                citation_name=citation_name,
                details=details,
                short_footnote=short_footnote,
                footnote=footnote,
                bibliography=bibliography,
                quality=quality,
                is_private=bool(_column(row, "IsPrivate", 0)),
            )
        )
    return out


def _field_map(details: tuple[DetailField, ...]) -> dict[str, str]:
    """The fields, keyed by the name RootsMagic knows them by.

    RootsMagic matches a field name without regard to case, and the
    names are the ones the source template defines, so the map is
    keyed in lower case.
    """
    return {
        detail.name.strip().casefold(): detail.value
        for detail in details
        if detail.name.strip()
    }


def _citation_fields(
    source: SourceRecord | None, details: tuple[DetailField, ...]
) -> dict[str, str]:
    """The fields a citation is rendered from.

    RootsMagic combines the master source's fields with the
    citation's own, and the citation's own wins where the two have a
    field of the same name. A citation's own field with nothing in it
    leaves the master's value alone: a field nothing was written in is
    not a field that was emptied.
    """
    fields = _field_map(source.details) if source is not None else {}
    for name, value in _field_map(details).items():
        if value.strip():
            fields[name] = value
    return fields


def _detail_fields(
    blob, kind: str, owner_id: int, dropped: dict[str, int]
) -> tuple[tuple[DetailField, ...], str]:
    """A source's or citation's detail fields, and whatever could not be read.

    A blob this importer cannot parse is content the researcher wrote,
    so it is counted in the report and the raw text is carried into
    the source's or the citation's note rather than dropped.

    A field with a value but no name cannot become an attribute, since
    Gramps gives an attribute its type as well as its value, so it is
    counted rather than dropped without a word.
    """
    try:
        details = parse_fields(blob)
    except FieldsError as exc:
        _log.warning("%s %s: %s", kind, owner_id, exc)
        dropped[f"unreadable_{kind}_fields"] += 1
        return (), exc.text

    unnamed = sum(
        1 for detail in details if not detail.name.strip() and detail.value.strip()
    )
    if unnamed:
        dropped["unnamed_detail_fields"] += unnamed
    return details, ""


def _citation_notes(
    citation_name: str,
    details: tuple[DetailField, ...],
    ref_number: str,
    quality: str,
    short_footnote: str,
    footnote: str,
    bibliography: str,
    unreadable: str,
) -> tuple[str, ...]:
    """Everything a RootsMagic citation holds that Gramps has no field for.

    Gramps gives a citation a source and a page. RootsMagic gives it a
    label, a set of detail fields, the footnote it renders from them
    and a reference number as well. Each of those goes into a note of
    its own on the citation, so none of it is lost.

    One RootsMagic string per note, and every note a single line. A
    Gramps note is one block of text, and a note that sprawls over
    five labelled lines reads as a dump of the import rather than as
    the researcher's citation. RootsMagic's own citation strings are
    single lines; its detail fields are a list of name/value rows, and
    they are set out here as one row per field, separated by
    semicolons — which is how the researcher's own Gramps tree holds
    them.

    The notes come in the order the researcher's own tree holds them:
    the citation RootsMagic renders first, then the fields it was
    rendered from, then the rest. The rendered citation is the note
    that carries RootsMagic's styling, so it is the one a researcher
    meets first.
    """
    notes: list[str] = []

    if footnote:
        notes.append(f"Footnote: {footnote}")
    if short_footnote:
        notes.append(f"Short footnote: {short_footnote}")
    if bibliography:
        notes.append(f"Bibliography: {bibliography}")

    fields = _citation_field_row(details)
    if fields:
        notes.append(fields)

    if citation_name:
        notes.append(f"Citation name: {citation_name}")
    if unreadable:
        notes.append(f"Detail fields, as RootsMagic wrote them: {unreadable}")
    if ref_number:
        notes.append(f"Detail Ref#: {ref_number}")
    if quality:
        notes.append(f"Quality: {quality}")

    return tuple(notes)


def _citation_field_row(details: tuple[DetailField, ...]) -> str:
    """A citation's detail fields as one line of name/value pairs.

    RootsMagic's detail fields are the rows of a source template: a
    name the template asks for, and what the researcher put in it.
    A field with nothing in it is not carried over — there is no
    value to show, and a row of empties says nothing.
    """
    rows: list[str] = []
    for detail in details:
        value = detail.value.strip()
        if not value:
            continue
        name = detail.name.strip()
        rows.append(f"{name}: {value}" if name else value)
    return "; ".join(rows)


def _column(row, key: str, default):
    """A column's value, or ``default`` when the column is not there.

    RootsMagic's citation table has carried different columns over the
    years. A tree that lacks one should still be read, rather than have
    every citation in it dropped on the floor.
    """
    try:
        value = row[key]
    except IndexError:
        return default
    return default if value is None else value


def _text(row, key: str) -> str:
    """A column's text, or an empty string when the column is not there.

    RootsMagic has kept some of its text columns as BLOBs over the
    years, and text that arrives as bytes has to be decoded before the
    markup resolver can read it.
    """
    value = _column(row, key, "")
    if isinstance(value, (bytes, bytearray)):
        return bytes(value).decode("utf-8", "replace")
    return str(value)


# --- media / repositories ---------------------------------------------------


def _load_media(con: sqlite3.Connection, dropped: dict[str, int]) -> list[MediaRecord]:
    """Every media item."""
    rows = _fetch(
        con,
        "SELECT MediaID, MediaType, MediaPath, MediaFile, URL, Caption, "
        "RefNumber, Date, SortDate, Description FROM MultimediaTable "
        "ORDER BY MediaID",
    )
    out: list[MediaRecord] = []
    for r in rows:
        date = parse_date(r["Date"] or "", r["SortDate"] or 0)
        if date.modifier == MOD_TEXT:
            dropped["media_dates_unreadable"] += 1
        if date.unknown_modifier:
            dropped["media_dates_unknown_modifier"] += 1
        out.append(
            MediaRecord(
                media_id=r["MediaID"],
                media_type=r["MediaType"] or 0,
                media_path=r["MediaPath"] or "",
                media_file=r["MediaFile"] or "",
                url=r["URL"] or "",
                caption=r["Caption"] or "",
                ref_number=r["RefNumber"] or "",
                date=date,
                sort_date=r["SortDate"] or 0,
                description=r["Description"] or "",
            )
        )
    return out


def _load_repositories(
    con: sqlite3.Connection, notes: _Notes, dropped: dict[str, int]
) -> list[RepositoryRecord]:
    """The addresses that a *source* points at.

    RootsMagic has no repository entity. An address attached to a
    source is the repository that holds it; an address attached to a
    person is that person's own address, and is not a repository.
    """
    rows = _fetch(
        con,
        "SELECT DISTINCT a.AddressID, a.Name, a.Street1, a.Street2, a.City, "
        "a.State, a.Zip, a.Country, a.Phone1, a.Email, a.URL, a.Note "
        "FROM AddressTable a "
        "JOIN AddressLinkTable al ON al.AddressID = a.AddressID "
        "WHERE al.OwnerType = 3 ORDER BY a.AddressID",
    )

    total_addresses = _fetch(con, "SELECT COUNT(*) AS n FROM AddressTable")
    total = total_addresses[0]["n"] if total_addresses else 0

    out: list[RepositoryRecord] = []
    for row in rows:
        note_text = row["Note"] or ""
        if note_text:
            notes.add(
                OWNER_REPOSITORY,
                row["AddressID"],
                NOTE_TYPES["AddressTable.Note"],
                note_text,
            )
        out.append(
            RepositoryRecord(
                address_id=row["AddressID"],
                name=row["Name"] or "",
                street=row["Street1"] or "",
                street2=row["Street2"] or "",
                city=row["City"] or "",
                state=row["State"] or "",
                postal_code=row["Zip"] or "",
                country=row["Country"] or "",
                phone=row["Phone1"] or "",
                email=row["Email"] or "",
                url=row["URL"] or "",
                note_text=note_text,
            )
        )
    if total > len(out):
        dropped["addresses_not_repositories"] = total - len(out)
    return out


# --- cross-reference attachment --------------------------------------------


def _attach_citations(
    con: sqlite3.Connection,
    people: list[PersonRecord],
    families: list[FamilyRecord],
    events: list[EventRecord],
    sources: list[SourceRecord],
    citations: list[CitationRecord],
    dropped: dict[str, int],
) -> None:
    """Attach ``CitationID``s to their owners.

    ``walk_citation_links`` does the work and already folds RootsMagic's
    two out-of-enum person-level owner types (7 and 19) into the
    person bucket — dropping them cost 33 attributions in a 429-person
    tree, and four citations that were reachable only through them.

    Two of RootsMagic's attachments have no Gramps equivalent, and are
    counted rather than lost — see
    :func:`_count_unholdable_citations`.
    """
    links = walk_citation_links(con)

    _count_unholdable_citations(links, citations, dropped)

    def _by_id(records, attr):
        return {getattr(r, attr): r for r in records}

    people_by_id = _by_id(people, "person_id")
    families_by_id = _by_id(families, "family_id")
    events_by_id = _by_id(events, "event_id")
    sources_by_id = _by_id(sources, "source_id")
    citations_by_id = _by_id(citations, "citation_id")

    for pid, cids in links["Person"].items():
        rec = people_by_id.get(pid)
        if rec is not None:
            people_by_id[pid] = _replace(rec, citation_ids=tuple(cids))
    for fid, cids in links["Family"].items():
        rec = families_by_id.get(fid)
        if rec is not None:
            families_by_id[fid] = _replace(rec, citation_ids=tuple(cids))
    for eid, cids in links["Event"].items():
        rec = events_by_id.get(eid)
        if rec is not None:
            events_by_id[eid] = _replace(rec, citation_ids=tuple(cids))
    for sid, cids in links["Source"].items():
        rec = sources_by_id.get(sid)
        if rec is not None:
            sources_by_id[sid] = _replace(rec, citation_ids=tuple(cids))
    # A citation attached to another citation is kept on the record, so
    # that the citation is not mistaken for one nothing points at. The
    # attachment itself cannot be carried across.
    for cid, cids in links["Citation"].items():
        rec = citations_by_id.get(cid)
        if rec is not None:
            citations_by_id[cid] = _replace(rec, citation_ids=tuple(cids))

    # Replace the lists in place so the caller's lists see the new
    # records. The dataclasses are frozen, so this is a rebuild.
    people[:] = list(people_by_id.values())
    families[:] = list(families_by_id.values())
    events[:] = list(events_by_id.values())
    sources[:] = list(sources_by_id.values())
    citations[:] = list(citations_by_id.values())


def _attach_media(
    con: sqlite3.Connection,
    people: list[PersonRecord],
    families: list[FamilyRecord],
    events: list[EventRecord],
    sources: list[SourceRecord],
    citations: list[CitationRecord],
    media: list[MediaRecord],
) -> None:
    """Attach ``MediaID``s to their owners."""
    owners = media_owner_map(con)

    def _collect(owner_type: int, owner_id: int) -> tuple[int, ...]:
        return tuple(owners.get((owner_type, owner_id), ()))

    people[:] = [
        _replace(p, media_ids=_collect(OWNER_PERSON, p.person_id)) for p in people
    ]
    families[:] = [
        _replace(f, media_ids=_collect(OWNER_FAMILY, f.family_id)) for f in families
    ]
    events[:] = [
        _replace(e, media_ids=_collect(OWNER_EVENT, e.event_id)) for e in events
    ]
    sources[:] = [
        _replace(s, media_ids=_collect(OWNER_SOURCE, s.source_id)) for s in sources
    ]
    citations[:] = [
        _replace(c, media_ids=_collect(OWNER_CITATION, c.citation_id))
        for c in citations
    ]


def _attach_repository_ids(
    con: sqlite3.Connection,
    sources: list[SourceRecord],
    repositories: list[RepositoryRecord],
) -> None:
    """Attach the repository (address) ids each source is held in."""
    rows = _fetch(
        con,
        "SELECT OwnerID, AddressID FROM AddressLinkTable WHERE OwnerType = 3 "
        "ORDER BY OwnerID, AddressID",
    )
    by_source: dict[int, list[int]] = defaultdict(list)
    for row in rows:
        by_source[row["OwnerID"]].append(row["AddressID"])

    known = {r.address_id for r in repositories}
    sources[:] = [
        _replace(
            s,
            repository_ids=tuple(
                a for a in by_source.get(s.source_id, ()) if a in known
            ),
        )
        for s in sources
    ]


def _count_unholdable_citations(
    links: CitationLinks, citations: list[CitationRecord], dropped: dict[str, int]
) -> None:
    """Count the citation attachments Gramps cannot carry.

    RootsMagic attaches a citation to a source, and to another
    citation. Gramps can do neither: a Gramps source cannot own
    citations, and neither can a Gramps citation. The citation itself
    still comes across — it is the researcher's work — but the
    attachment is lost, so it is counted and the import report says so.

    A citation attached to a source that also has another owner keeps
    that owner in Gramps; only the attachment to the source is lost.
    """
    known = {c.citation_id for c in citations}

    on_sources = {
        cid for cids in links["Source"].values() for cid in cids if cid in known
    }
    if on_sources:
        dropped["citations_on_sources"] = len(on_sources)

    on_citations = {
        cid for cids in links["Citation"].values() for cid in cids if cid in known
    }
    if on_citations:
        dropped["citations_on_citations"] = len(on_citations)


def _replace(record, **changes):
    """A frozen dataclass copy with some fields changed."""
    import dataclasses

    return dataclasses.replace(record, **changes)


def _count_orphans(
    people: list[PersonRecord],
    families: list[FamilyRecord],
    events: list[EventRecord],
    sources: list[SourceRecord],
    citations: list[CitationRecord],
    media: list[MediaRecord],
    dropped: dict[str, int],
) -> None:
    """Count the records that reach Gramps with no owner.

    RootsMagic trees routinely contain citations and sources that
    nothing links to, and media that is linked but has no file. They
    are imported rather than dropped — they are the researcher's work —
    but the import report says how many there are, so the number is
    never silently different from what RootsMagic holds.

    The counts are kept under identifiers, not under the wording the
    report shows: the importer holds that wording, so that the whole
    report is written in one place and can be translated as a whole.
    """
    linked_citations: set[int] = set()
    for record in list(people) + list(families) + list(events) + list(sources):
        linked_citations.update(record.citation_ids)
    # A citation attached to another citation has an owner in
    # RootsMagic, even though Gramps cannot carry that attachment, so it
    # is not an orphan. The attachment is counted instead.
    for record in citations:
        linked_citations.update(record.citation_ids)

    orphan_citations = [c for c in citations if c.citation_id not in linked_citations]
    if orphan_citations:
        dropped["citations_without_owner"] = len(orphan_citations)

    cited_sources = {c.source_id for c in citations if c.source_id}
    orphan_sources = [s for s in sources if s.source_id not in cited_sources]
    if orphan_sources:
        dropped["sources_without_citation"] = len(orphan_sources)

    linked_media: set[int] = set()
    for record in list(people) + list(families) + list(events) + list(sources):
        linked_media.update(record.media_ids)
    for record in citations:
        linked_media.update(record.media_ids)
    orphan_media = [m for m in media if m.media_id not in linked_media]
    if orphan_media:
        dropped["media_without_owner"] = len(orphan_media)

    # An event owned by a source has no home in Gramps: a Gramps source
    # cannot hold events, and a person or family cannot claim an event
    # that is really about a publication. The event is still imported —
    # it is the researcher's work — but it reaches the tree with no
    # owner, and the report says so.
    source_owned = [e for e in events if e.owner_type == EVENT_OWNER_SOURCE]
    if source_owned:
        dropped["events_owned_by_source"] = len(source_owned)
