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

"""RootsMagic records → Gramps objects.

One builder per Gramps object type. Every builder is a pure function
of a :mod:`rmimport.records` record plus a :class:`Context`, so each
can be tested on its own without a database.

Two conventions run through all of them:

* **The RootsMagic identity is kept.** Every object that Gramps gives
  an attribute slot records where it came from — a person's RootsMagic
  UUID as ``_UID``, the others as ``_RMID``, which names the table as
  well as the id (``Event:12``) — so an imported object can always be
  traced back to the record it was made from. Gramps gives places,
  repositories and notes no attribute slot, so those three cannot
  carry theirs; that limit is stated rather than hidden.
* **Nothing is invented.** Where RootsMagic has no equivalent for
  something Gramps can hold, the thing is left out and counted, not
  guessed at.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from gramps.gen.lib import (
    Citation,
    Event,
    Family,
    Media,
    Note,
    Person,
    Place,
    Repository,
    Source,
)
from gramps.gen.lib.address import Address
from gramps.gen.lib.attribute import Attribute
from gramps.gen.lib.attrtype import AttributeType
from gramps.gen.lib.childref import ChildRef
from gramps.gen.lib.eventref import EventRef
from gramps.gen.lib.eventroletype import EventRoleType
from gramps.gen.lib.eventtype import EventType
from gramps.gen.lib.familyreltype import FamilyRelType
from gramps.gen.lib.mediaref import MediaRef
from gramps.gen.lib.name import Name
from gramps.gen.lib.nametype import NameType
from gramps.gen.lib.placename import PlaceName
from gramps.gen.lib.placeref import PlaceRef
from gramps.gen.lib.placetype import PlaceType
from gramps.gen.lib.reporef import RepoRef
from gramps.gen.lib.repotype import RepositoryType
from gramps.gen.lib.srcattribute import SrcAttribute
from gramps.gen.lib.srcmediatype import SourceMediaType
from gramps.gen.lib.surname import Surname
from gramps.gen.lib.url import Url
from gramps.gen.lib.urltype import UrlType

from .grampsdate import to_gramps_date
from .grampsnote import build_note as build_gramps_note
from .grampsnote import plain_text_of
from .handles import (
    OWNER_CITATION,
    OWNER_EVENT,
    OWNER_FAMILY,
    OWNER_PERSON,
    OWNER_PLACE,
    OWNER_REPOSITORY,
    OWNER_SOURCE,
    Handles,
)
from .mapping import (
    child_relation_for,
    event_type_for,
    gender_for,
    mime_for,
    name_type_for,
)
from .records import (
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
)


#: The attribute type name used to carry a RootsMagic UUID.
UID_ATTRIBUTE = "_UID"

#: The attribute type name used to carry any other RootsMagic id.
RMID_ATTRIBUTE = "_RMID"

#: ``SrcAttributeType``'s custom marker. Spelled out here so the
#: import does not have to reach into the type module's internals.
SrcAttributeType_CUSTOM = 0


@dataclass
class Context:
    """What the builders need beyond the record itself.

    ``handles``
        The RootsMagic id → Gramps handle mapping.
    ``events``
        Every event, by RootsMagic id — a person builder needs the
        event's type and primary flag to decide which reference is the
        birth and which the death.
    ``notes``
        Which note handles hang off which owner, as
        ``{(owner_type, owner_id): (handle, ...)}``.
    """

    handles: Handles
    events: dict[int, EventRecord] = field(default_factory=dict)
    notes: dict[tuple[int, int], tuple[str, ...]] = field(default_factory=dict)

    def notes_for(self, owner_type: int, owner_id: int) -> tuple[str, ...]:
        """The note handles attached to one owner."""
        return self.notes.get((owner_type, owner_id), ())


# --- small helpers ---------------------------------------------------------


def _rm_attribute(type_name: str, value: str) -> Attribute:
    """An attribute recording a RootsMagic identifier."""
    attribute = Attribute()
    attribute.set_type((AttributeType.CUSTOM, type_name))
    attribute.set_value(value)
    return attribute


def _rm_id_attribute(kind: str, rm_id: int) -> Attribute:
    """An attribute recording which RootsMagic record an object came from.

    RootsMagic's own identifiers are integers that mean nothing outside
    RootsMagic, but they are the only way back to the original record
    once the object lives in Gramps. The value names the table as well
    as the id, so it reads as ``Event:12`` rather than a bare number.
    """
    return _rm_attribute(RMID_ATTRIBUTE, f"{kind}:{rm_id}")


def _src_attribute(type_name: str, value: str) -> SrcAttribute:
    """A Gramps source attribute: a name and a value.

    Gramps gives sources and citations *source* attributes rather than
    plain ones, so both carry their fields this way.
    """
    attribute = SrcAttribute()
    attribute.set_type((SrcAttributeType_CUSTOM, type_name))
    attribute.set_value(value)
    return attribute


def _rm_src_id_attribute(kind: str, rm_id: int) -> SrcAttribute:
    """The same, for the objects Gramps gives source attributes to.

    Sources and citations keep source attributes rather than plain
    ones, so the same value needs a different object to carry it.
    """
    return _src_attribute(RMID_ATTRIBUTE, f"{kind}:{rm_id}")


def _add_detail_attributes(obj, details) -> None:
    """One Gramps attribute per RootsMagic detail field.

    RootsMagic's source and citation templates ask for a set of
    fields — the author, the publisher, the page, the access
    date — and the researcher fills in what they know. Gramps
    holds a name and a value on a source and on a citation, so each
    field becomes an attribute of its own, carrying the template's
    own field name as the attribute's type.

    The value is the researcher's own words. RootsMagic's markup is
    resolved to plain text, because a Gramps attribute holds no
    styling and a literal tag in the value would read as a defect
    rather than as the researcher's emphasis.
    """
    for detail in details:
        name = detail.name.strip()
        value = plain_text_of(detail.value).strip()
        if not name or not value:
            continue
        obj.add_attribute(_src_attribute(name, value))


def _media_ref(handle: str) -> MediaRef:
    """A media reference to one media object."""
    reference = MediaRef()
    reference.set_reference_handle(handle)
    return reference


def _event_ref(handle: str, role: int) -> EventRef:
    """An event reference with a role."""
    reference = EventRef()
    reference.set_reference_handle(handle)
    reference.set_role(role)
    return reference


# --- name ------------------------------------------------------------------


def build_name(record: NameRecord, name_type: int = NameType.BIRTH) -> Name:
    """Build a Gramps name from a RootsMagic name row.

    RootsMagic keeps the prefix and suffix of a name, and the prefix
    is Gramps' ``title`` while the suffix is Gramps' ``suffix``. The
    nickname is a name-level field in both.
    """
    name = Name()
    name.set_type(name_type)
    name.set_first_name(record.given)
    if record.suffix:
        name.set_suffix(record.suffix)
    if record.prefix:
        name.set_title(record.prefix)
    if record.nickname:
        name.set_nick_name(record.nickname)

    surname = Surname()
    surname.set_surname(record.surname)
    surname.set_primary(True)
    name.add_surname(surname)
    name.set_primary_surname(0)

    return name


# --- person ----------------------------------------------------------------


def build_person(record: PersonRecord, ctx: Context) -> Person:
    """Build a Gramps person.

    The person's event references are ordered so that RootsMagic's
    *primary* event of a type is offered first for the birth and death
    slots — Gramps uses those two slots to decide which of several
    births or deaths is the one that matters.
    """
    person = Person()
    person.set_handle(ctx.handles.person[record.person_id])

    person.set_primary_name(build_name(record.primary_name, NameType.BIRTH))
    for alternate in record.alt_names:
        person.add_alternate_name(
            build_name(alternate, name_type_for(alternate.name_type))
        )

    person.set_gender(gender_for(record.sex))
    person.set_privacy(record.is_private)

    _add_person_events(person, record.event_ids, ctx)

    for family_id in record.child_family_ids:
        handle = ctx.handles.family.get(family_id)
        if handle:
            person.add_family_handle(handle)
    for family_id in record.parent_family_ids:
        handle = ctx.handles.family.get(family_id)
        if handle:
            person.add_parent_family_handle(handle)

    for citation_id in record.citation_ids:
        handle = ctx.handles.citation.get(citation_id)
        if handle:
            person.add_citation(handle)
    for handle in ctx.notes_for(OWNER_PERSON, record.person_id):
        person.add_note(handle)
    for media_id in record.media_ids:
        handle = ctx.handles.media.get(media_id)
        if handle:
            person.add_media_reference(_media_ref(handle))

    if record.unique_id:
        person.add_attribute(_rm_attribute(UID_ATTRIBUTE, record.unique_id))

    return person


def _add_person_events(
    person: Person, event_ids: tuple[int, ...], ctx: Context
) -> None:
    """Attach a person's events, filling in the birth and death slots.

    This follows the same rule Gramps' own XML importer uses: the first
    birth event becomes the person's birth reference and the first death
    event becomes the death reference, and everything else is an
    ordinary event reference.
    """
    ordered = sorted(
        event_ids,
        key=lambda eid: (
            not ctx.events[eid].is_primary if eid in ctx.events else True,
            eid,
        ),
    )
    for event_id in ordered:
        handle = ctx.handles.event.get(event_id)
        if not handle:
            continue
        event = ctx.events.get(event_id)
        event_type = event.event_type_name.strip().lower() if event else ""
        if event_type == "birth" and person.get_birth_ref() is None:
            person.set_birth_ref(_event_ref(handle, EventRoleType.PRIMARY))
        elif event_type == "death" and person.get_death_ref() is None:
            person.set_death_ref(_event_ref(handle, EventRoleType.PRIMARY))
        else:
            person.add_event_ref(_event_ref(handle, EventRoleType.PRIMARY))


# --- family ----------------------------------------------------------------


def build_family(record: FamilyRecord, ctx: Context) -> Family:
    """Build a Gramps family.

    RootsMagic has no relationship field, so a family with both
    parents present becomes "Married" and a family with one or no
    parent becomes "Unknown" — the researcher can say more in Gramps.
    """
    family = Family()
    family.set_handle(ctx.handles.family[record.family_id])

    if record.father_id and record.mother_id:
        family.set_relationship(FamilyRelType.MARRIED)
    else:
        family.set_relationship(FamilyRelType.UNKNOWN)

    father = ctx.handles.person.get(record.father_id)
    if father:
        family.set_father_handle(father)
    mother = ctx.handles.person.get(record.mother_id)
    if mother:
        family.set_mother_handle(mother)

    for child in record.children:
        handle = ctx.handles.person.get(child.child_id)
        if not handle:
            continue
        reference = ChildRef()
        reference.set_reference_handle(handle)
        # RootsMagic records, for each child, how that child relates to
        # the family's father and to the family's mother. The codes are
        # RootsMagic's own — 0 is Birth, which is what it writes for an
        # ordinary biological child — so they are translated rather than
        # read as a yes/no.
        reference.set_father_relation(child_relation_for(child.rel_father))
        reference.set_mother_relation(child_relation_for(child.rel_mother))
        family.add_child_ref(reference)

    for event_id in record.event_ids:
        handle = ctx.handles.event.get(event_id)
        if handle:
            family.add_event_ref(_event_ref(handle, EventRoleType.FAMILY))

    for citation_id in record.citation_ids:
        handle = ctx.handles.citation.get(citation_id)
        if handle:
            family.add_citation(handle)
    for handle in ctx.notes_for(OWNER_FAMILY, record.family_id):
        family.add_note(handle)
    for media_id in record.media_ids:
        handle = ctx.handles.media.get(media_id)
        if handle:
            family.add_media_reference(_media_ref(handle))

    family.add_attribute(_rm_id_attribute("Family", record.family_id))

    return family


# --- event -----------------------------------------------------------------


def build_event(record: EventRecord, ctx: Context) -> Event:
    """Build a Gramps event."""
    event = Event()
    event.set_handle(ctx.handles.event[record.event_id])

    event.set_type(event_type_for(record.event_type_name))
    if record.description:
        event.set_description(record.description)

    # A RootsMagic "site" is a place detail — a spot inside the place.
    # Gramps' event holds one place, and the more specific one is the
    # site, so the site wins and the place becomes its parent.
    place_id = record.site_id or record.place_id
    place_handle = ctx.handles.place.get(place_id)
    if place_handle:
        event.set_place_handle(place_handle)

    event.set_date_object(to_gramps_date(record.date))

    for citation_id in record.citation_ids:
        handle = ctx.handles.citation.get(citation_id)
        if handle:
            event.add_citation(handle)
    for handle in ctx.notes_for(OWNER_EVENT, record.event_id):
        event.add_note(handle)
    for media_id in record.media_ids:
        handle = ctx.handles.media.get(media_id)
        if handle:
            event.add_media_reference(_media_ref(handle))

    event.add_attribute(_rm_id_attribute("Event", record.event_id))

    return event


# --- place -----------------------------------------------------------------


def build_place(record: PlaceRecord, ctx: Context) -> Place:
    """Build a Gramps place.

    A RootsMagic place detail (a site inside a place) becomes a Gramps
    place enclosed by the place it belongs to, which is how Gramps
    models the same idea.
    """
    place = Place()
    place.set_handle(ctx.handles.place[record.place_id])

    place.set_title(record.name)
    place.set_name(PlaceName(value=record.name))
    place.set_type(PlaceType.UNKNOWN)
    if record.abbrev:
        place.set_code(record.abbrev)

    if record.latitude:
        place.set_latitude(f"{record.latitude:.6f}")
    if record.longitude:
        place.set_longitude(f"{record.longitude:.6f}")

    if record.parent_place_id:
        parent = ctx.handles.place.get(record.parent_place_id)
        if parent:
            reference = PlaceRef()
            reference.set_reference_handle(parent)
            place.add_placeref(reference)

    for handle in ctx.notes_for(OWNER_PLACE, record.place_id):
        place.add_note(handle)

    # Gramps gives a place no attribute slot, so the RootsMagic id has
    # nowhere on the object to go. It is left off rather than faked
    # into the title, the code or the name.
    return place


# --- source ----------------------------------------------------------------


def build_source(record: SourceRecord, ctx: Context) -> Source:
    """Build a Gramps source.

    RootsMagic has no author column on a source, so the author is left
    empty rather than invented. The reference number becomes a source
    attribute of type "Identification Number", which is what it is.

    The source's own detail fields — the author, the publisher,
    the date of publication and whatever else the source template asks
    for — become an attribute each, carrying the template's own
    field name.
    """
    source = Source()
    source.set_handle(ctx.handles.source[record.source_id])

    source.set_title(record.name)
    source.set_privacy(record.is_private)

    if record.ref_number:
        source.add_attribute(
            _src_attribute("Identification Number", record.ref_number)
        )
    source.add_attribute(_rm_src_id_attribute("Source", record.source_id))
    _add_detail_attributes(source, record.details)

    for repository_id in record.repository_ids:
        handle = ctx.handles.repository.get(repository_id)
        if handle:
            reference = RepoRef()
            reference.set_reference_handle(handle)
            reference.set_media_type(SourceMediaType.BOOK)
            source.add_repo_reference(reference)

    for handle in ctx.notes_for(OWNER_SOURCE, record.source_id):
        source.add_note(handle)
    for media_id in record.media_ids:
        handle = ctx.handles.media.get(media_id)
        if handle:
            source.add_media_reference(_media_ref(handle))

    return source


# --- citation --------------------------------------------------------------


def build_citation(record: CitationRecord, ctx: Context) -> Citation | None:
    """Build a Gramps citation, or ``None`` if it has no source.

    A Gramps citation must point at a source. A RootsMagic citation
    whose source is missing from the tree cannot become one, so it is
    skipped and counted.

    The page is the citation's own page reference, read out of the
    RootsMagic detail fields, and those detail fields become an
    attribute each, carrying the template's own field name.
    Everything else the RootsMagic row holds — the researcher's
    transcription, their comments, the citation's label and detail
    fields and the footnote RootsMagic renders from them — arrives
    as notes on the citation.
    """
    source_handle = ctx.handles.source.get(record.source_id)
    if not source_handle:
        return None

    citation = Citation()
    citation.set_handle(ctx.handles.citation[record.citation_id])

    citation.set_reference_handle(source_handle)
    if record.page:
        citation.set_page(record.page)
    citation.set_confidence_level(Citation.CONF_NORMAL)
    if record.is_private:
        citation.set_privacy(True)

    citation.add_attribute(_rm_src_id_attribute("Citation", record.citation_id))
    _add_detail_attributes(citation, record.details)

    for handle in ctx.notes_for(OWNER_CITATION, record.citation_id):
        citation.add_note(handle)
    for media_id in record.media_ids:
        handle = ctx.handles.media.get(media_id)
        if handle:
            citation.add_media_reference(_media_ref(handle))

    return citation


# --- media -----------------------------------------------------------------


def media_has_file(record: MediaRecord) -> bool:
    """Whether a RootsMagic media row can become a Gramps media object.

    A Gramps media object with no path is not much use, so a RootsMagic
    media row with neither a URL nor a path is not imported.

    The importer asks this before it mints a handle, so that the
    objects that would point at such a media item point at nothing
    rather than at a handle that is not in the tree.
    """
    return bool(record.url or record.media_path)


def build_media(record: MediaRecord, ctx: Context) -> Media | None:
    """Build a Gramps media object, or ``None`` if it has no file.

    A Gramps media object with no path is not much use, so a RootsMagic
    media row with neither a URL nor a path is skipped and counted.
    """
    source = record.url or record.media_path
    if not media_has_file(record):
        return None

    media = Media()
    media.set_handle(ctx.handles.media[record.media_id])

    media.set_path(source)
    media.set_mime_type(mime_for(record.media_type))
    media.set_description(record.description or record.caption or record.media_file)
    media.set_date_object(to_gramps_date(record.date))

    media.add_attribute(_rm_id_attribute("Media", record.media_id))

    return media


# --- repository ------------------------------------------------------------


def build_repository(record: RepositoryRecord, ctx: Context) -> Repository:
    """Build a Gramps repository from a RootsMagic address.

    RootsMagic has no repository entity: an address that a source
    points at *is* the repository. An address with a web address is a
    web presence; anything else is a library.
    """
    repository = Repository()
    repository.set_handle(ctx.handles.repository[record.address_id])

    repository.set_name(record.name or "Unnamed repository")
    repository.set_type(
        RepositoryType.WEBSITE if record.url else RepositoryType.LIBRARY
    )

    if any(
        (
            record.street,
            record.street2,
            record.city,
            record.state,
            record.postal_code,
            record.country,
            record.phone,
        )
    ):
        address = Address()
        address.set_street(record.street)
        if record.street2:
            address.set_locality(record.street2)
        if record.city:
            address.set_city(record.city)
        if record.state:
            address.set_state(record.state)
        if record.country:
            address.set_country(record.country)
        if record.postal_code:
            address.set_postal_code(record.postal_code)
        if record.phone:
            address.set_phone(record.phone)
        repository.add_address(address)

    if record.url:
        url = Url()
        url.set_path(record.url)
        url.set_description(record.name or record.url)
        url.set_type(UrlType.WEB_HOME)
        repository.add_url(url)

    if record.email:
        url = Url()
        url.set_path(f"mailto:{record.email}")
        url.set_description(record.email)
        url.set_type(UrlType.EMAIL)
        repository.add_url(url)

    for handle in ctx.notes_for(OWNER_REPOSITORY, record.address_id):
        repository.add_note(handle)

    # Gramps gives a repository no attribute slot either, so its
    # RootsMagic id stays off the object.
    return repository


# --- note ------------------------------------------------------------------


def build_note(record: NoteRecord, handle: str) -> Note:
    """Build a Gramps note from a synthesised RootsMagic note.

    The handle is the one the importer minted for this note's
    ``(type, text)`` pair. It has to be set here: a Gramps note added
    without a handle is given a fresh one by the database, and the
    objects that reference the note would then point at a note that does
    not exist.
    """
    note = build_gramps_note(record.text, record.note_type)
    note.set_handle(handle)
    return note


__all__ = [
    "Context",
    "build_citation",
    "build_event",
    "build_family",
    "build_media",
    "build_name",
    "build_note",
    "build_person",
    "build_place",
    "build_repository",
    "build_source",
]
