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

"""The intermediate record types read out of a RootsMagic database.

These dataclasses are the seam between the SQL half of this addon and
the Gramps half. They mirror the RootsMagic tables closely enough to be
readable against ``rmread``'s schema reference, and carry nothing that
Gramps does not need.

Every cross-reference is expressed as a RootsMagic id — an integer
primary key, or a person's ``UniqueID`` — and never as a Gramps handle.
Handles are minted later, by the importer, so that a record set can be
built and inspected without a database in sight.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .rmdate import RmDate
from .rmfields import DetailField

#: RootsMagic ``PersonTable.Sex`` values.
#:
#: RM stores 0 = male, 1 = female, 2 = unknown. This is the *opposite*
#: of the order an earlier version of rmread's schema notes claimed,
#: and was corrected against a real tree — see rm2gramps' ``people.py``
#: for the three independent lines of evidence.
SEX_MALE = 0
SEX_FEMALE = 1
SEX_UNKNOWN = 2

#: RootsMagic ``ChildTable.RelFather`` / ``RelMother`` — how a child
#: relates to the family's father and to the family's mother.
#:
#: RootsMagic's own data definition gives eight values: 0 = Birth,
#: 1 = Adopted, 2 = Step, 3 = Foster, 4 = Related, 5 = Guardian,
#: 6 = Sealed, 7 = Unknown.
#:
#: The zero is the one that catches people out. RootsMagic writes
#: **0** for an ordinary biological child — Birth is its first value
#: and its default — so reading the column as a boolean turns every
#: ordinary parent-child link into "no relationship", and turns every
#: adopted child into a biological one. The codes are therefore carried
#: through as they are, and translated in :mod:`rmimport.mapping`.
REL_BIRTH = 0
REL_ADOPTED = 1
REL_STEP = 2
REL_FOSTER = 3
REL_RELATED = 4
REL_GUARDIAN = 5
REL_SEALED = 6
REL_UNKNOWN = 7

#: Every relationship code RootsMagic defines.
RELATION_CODES: frozenset[int] = frozenset(
    {
        REL_BIRTH,
        REL_ADOPTED,
        REL_STEP,
        REL_FOSTER,
        REL_RELATED,
        REL_GUARDIAN,
        REL_SEALED,
        REL_UNKNOWN,
    }
)


@dataclass(frozen=True)
class NameRecord:
    """One row of RootsMagic's ``NameTable``."""

    surname: str = ""
    given: str = ""
    prefix: str = ""
    suffix: str = ""
    nickname: str = ""
    #: RM ``NameType``: the name's *kind*, per RM's own lookup -
    #: 0 = unspecified, 1 = AKA, 2 = Birth, 3 = Immigrant, 4 = Maiden,
    #: 5 = Married, 6 = Nickname, 7 = Other Spelling.
    name_type: int = 0
    #: RM ``IsPrimary``: which row is the person's primary name. A
    #: separate fact from ``name_type``, which says what kind of name
    #: the row is.
    is_primary: bool = False


@dataclass(frozen=True)
class PersonRecord:
    """One row of RootsMagic's ``PersonTable`` plus everything attached."""

    person_id: int = 0
    #: RM's own UUID for the person. Stable across exports, and the
    #: natural key for a researcher to quote.
    unique_id: str = ""
    #: One of :data:`SEX_MALE`, :data:`SEX_FEMALE`, :data:`SEX_UNKNOWN`.
    sex: int = SEX_UNKNOWN
    is_private: bool = False
    living: bool = False
    primary_name: NameRecord = field(default_factory=NameRecord)
    alt_names: tuple[NameRecord, ...] = ()
    #: ``EventID``s of the events this person owns (``OwnerType = 0``).
    event_ids: tuple[int, ...] = ()
    #: ``FamilyID``s of the families this person is a *child* of.
    parent_family_ids: tuple[int, ...] = ()
    #: ``FamilyID``s of the families this person is a *parent* in.
    child_family_ids: tuple[int, ...] = ()
    #: ``CitationID``s attached to the person itself.
    citation_ids: tuple[int, ...] = ()
    #: ``MediaID``s attached to the person.
    media_ids: tuple[int, ...] = ()
    #: The person's own inline note, if any.
    note_text: str = ""


@dataclass(frozen=True)
class EventRecord:
    """One row of RootsMagic's ``EventTable``.

    ``owner_type`` / ``owner_id`` follow the ``EventTable`` enum:
    0 = person, 1 = family, 2 = source.
    """

    event_id: int = 0
    event_type: int = 0
    event_type_name: str = ""
    #: The event's date, parsed from RootsMagic's own date code.
    date: RmDate = field(default_factory=RmDate)
    sort_date: int = 0
    place_id: int = 0
    #: ``EventTable.SiteID`` — the *place detail* (a site within the
    #: place) the event happened at, if the researcher recorded one.
    site_id: int = 0
    is_primary: bool = False
    description: str = ""
    note_text: str = ""
    owner_type: int = 0
    owner_id: int = 0
    citation_ids: tuple[int, ...] = ()
    media_ids: tuple[int, ...] = ()


@dataclass(frozen=True)
class ChildRef:
    """One row of RootsMagic's ``ChildTable``."""

    child_id: int = 0
    child_order: int = 0
    #: RM's ``RelFather`` — the child's relationship to the family's
    #: father, as one of the :data:`RELATION_CODES`.
    rel_father: int = REL_BIRTH
    #: RM's ``RelMother`` — the child's relationship to the family's
    #: mother, as one of the :data:`RELATION_CODES`.
    rel_mother: int = REL_BIRTH


@dataclass(frozen=True)
class FamilyRecord:
    """One row of RootsMagic's ``FamilyTable`` plus everything attached."""

    family_id: int = 0
    father_id: int = 0
    mother_id: int = 0
    children: tuple[ChildRef, ...] = ()
    #: ``EventID``s of the events this family owns (``OwnerType = 1``).
    event_ids: tuple[int, ...] = ()
    citation_ids: tuple[int, ...] = ()
    media_ids: tuple[int, ...] = ()
    note_text: str = ""


@dataclass(frozen=True)
class PlaceRecord:
    """One row of RootsMagic's ``PlaceTable``.

    RootsMagic's ``PlaceType`` distinguishes three kinds of row:

    ``0``
        A place associated with records — the ordinary case.
    ``1``
        A master place — the canonical record behind a name.
    ``2``
        A *place detail*: a site within a place ("12 High Street" in
        "Bristol"). Its ``MasterID`` points at the place it belongs to,
        not at a canonical record.

    ``master_id`` means different things for the two kinds, so the
    importer reads ``place_type`` before it reads ``master_id``.
    """

    place_id: int = 0
    name: str = ""
    abbrev: str = ""
    #: RM's ``PlaceType``: 0 = place, 1 = master place, 2 = place detail.
    place_type: int = 0
    #: RM's ``MasterID`` — the canonical record for a place, or the
    #: parent place for a place detail.
    master_id: int = 0
    latitude: float = 0.0
    longitude: float = 0.0
    latlong_exact: bool = False
    note_text: str = ""
    #: The place this one sits inside, when it is a place detail.
    #: Resolved by the reader from ``MasterID``.
    parent_place_id: int = 0


@dataclass(frozen=True)
class TemplateRecord:
    """One row of RootsMagic's ``SourceTemplateTable``.

    A template holds the formats RootsMagic renders a citation with:
    the footnote, the short footnote and the bibliography entry. They
    are templates rather than finished text, so the citation's own
    fields have to be applied to them.
    """

    template_id: int = 0
    name: str = ""
    #: The format the full footnote is rendered from.
    footnote: str = ""
    #: The format the short footnote is rendered from.
    short_footnote: str = ""
    #: The format the bibliography entry is rendered from.
    bibliography: str = ""
    #: The kind of each of the template's fields, where the
    #: definitions could be read. A field whose kind is not known is
    #: judged by the shape of its value instead.
    field_types: dict[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class SourceRecord:
    """One row of RootsMagic's ``SourceTable``."""

    source_id: int = 0
    name: str = ""
    ref_number: str = ""
    #: The ``SourceTemplateTable`` row the source is rendered with.
    template_id: int = 0
    #: The researcher's verbatim transcription of the source.
    actual_text: str = ""
    #: The researcher's own comments about the source.
    comments: str = ""
    #: The source's own detail fields — the author, the publisher, the
    #: date of publication and whatever else the source template asks
    #: for. RootsMagic keeps them in a blob of the same shape a
    #: citation's detail fields come in.
    details: tuple[DetailField, ...] = ()
    is_private: bool = False
    citation_ids: tuple[int, ...] = ()
    media_ids: tuple[int, ...] = ()
    #: ``AddressID``s of the repositories that hold this source.
    repository_ids: tuple[int, ...] = ()


@dataclass(frozen=True)
class CitationRecord:
    """One row of RootsMagic's ``CitationTable``."""

    citation_id: int = 0
    source_id: int = 0
    #: RM's "Detail Ref#" — an optional reference number the researcher
    #: gives to the citation. It is *not* the page: RM keeps the page
    #: in the citation's detail fields.
    ref_number: str = ""
    #: The citation's page, read from its detail fields.
    page: str = ""
    #: The researcher's verbatim transcription of this citation.
    actual_text: str = ""
    comments: str = ""
    #: The label RootsMagic shows for this citation in its list.
    citation_name: str = ""
    #: The citation's own detail fields — the page, the access date,
    #: the URL and whatever else the source template asks for.
    details: tuple[DetailField, ...] = ()
    #: The rendered citation strings. RootsMagic builds these by
    #: applying the source template, so they are a rendering of the
    #: citation's fields rather than anything the researcher wrote —
    #: but they are the wording RootsMagic itself would print, and a
    #: researcher comparing the two trees wants to see them.
    #:
    #: RootsMagic stores the footnote and the short footnote on the
    #: citation only when it has rendered them itself. Where it
    #: stored nothing, these hold the rendering worked out from the
    #: source template instead.
    short_footnote: str = ""
    footnote: str = ""
    #: The bibliography RootsMagic stored on the citation. The
    #: bibliography a source contributes to a report's list of
    #: sources is rendered onto the source itself.
    bibliography: str = ""
    #: The evidence-quality tag RootsMagic records against the
    #: citation itself.
    quality: str = ""
    is_private: bool = False
    media_ids: tuple[int, ...] = ()
    #: ``CitationID``s attached to this citation. RootsMagic can
    #: attach a citation to another citation; Gramps cannot, so the
    #: importer counts those attachments rather than carrying them.
    citation_ids: tuple[int, ...] = ()


@dataclass(frozen=True)
class MediaRecord:
    """One row of RootsMagic's ``MultimediaTable``."""

    media_id: int = 0
    #: RM's own media kind code: 1 = image, 2 = document, …
    media_type: int = 0
    media_path: str = ""
    media_file: str = ""
    url: str = ""
    caption: str = ""
    ref_number: str = ""
    #: The media item's date, parsed from RootsMagic's own date code.
    date: RmDate = field(default_factory=RmDate)
    sort_date: int = 0
    description: str = ""


@dataclass(frozen=True)
class RepositoryRecord:
    """One row of RootsMagic's ``AddressTable``.

    RootsMagic has no repository entity: an address that a source
    points at *is* the repository.
    """

    address_id: int = 0
    name: str = ""
    street: str = ""
    street2: str = ""
    city: str = ""
    state: str = ""
    postal_code: str = ""
    country: str = ""
    phone: str = ""
    email: str = ""
    url: str = ""
    note_text: str = ""


@dataclass(frozen=True)
class NoteRecord:
    """One synthesised note.

    RootsMagic has no note table — notes are inline on their owner.
    The importer collects them, dedups them by ``(type, text)`` and
    turns each unique pair into one of these.

    ``note_type`` is a Gramps note type name. ``text`` is the raw
    RootsMagic markup, still carrying its ``<b>`` / ``<i>`` tags.
    """

    note_type: str = "General"
    text: str = ""
    #: The owners this note hangs off, as ``(owner_type, owner_id)``
    #: pairs using the global link-table enum.
    owners: tuple[tuple[int, int], ...] = ()


@dataclass(frozen=True)
class Tree:
    """Everything read out of one RootsMagic database."""

    rm_version: int = 0
    people: tuple[PersonRecord, ...] = ()
    families: tuple[FamilyRecord, ...] = ()
    events: tuple[EventRecord, ...] = ()
    places: tuple[PlaceRecord, ...] = ()
    sources: tuple[SourceRecord, ...] = ()
    citations: tuple[CitationRecord, ...] = ()
    media: tuple[MediaRecord, ...] = ()
    repositories: tuple[RepositoryRecord, ...] = ()
    notes: tuple[NoteRecord, ...] = ()
    #: RootsMagic ``FactTypeTable`` — event type id → display name.
    fact_types: dict[int, str] = field(default_factory=dict)
    #: Counts of the things RootsMagic holds that Gramps has no home
    #: for. Surfaced in the import report rather than dropped silently.
    #:
    #: The keys are identifiers, not the wording the report shows: the
    #: importer holds that wording, so the whole report is written in
    #: one place and can be translated as a whole.
    dropped: dict[str, int] = field(default_factory=dict)
