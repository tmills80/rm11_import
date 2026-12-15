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

"""The RootsMagic → Gramps vocabulary tables.

RootsMagic and Gramps both have a vocabulary of event types, name
types and media kinds, and neither is a subset of the other. This
module holds the translation tables, and nothing else — no Gramps
objects are built here.

The event-type table is explicit rather than derived from a name
comparison. RootsMagic spells some types the way a genealogist would
("Christen", "Adoption") and Gramps spells them the way its own type
list does ("Christening", "Adopted"), so a case-insensitive match is
not enough; and RootsMagic lets a researcher invent their own fact
types, which must become Gramps *custom* event types carrying the
researcher's own name.
"""

from __future__ import annotations

from gramps.gen.lib.childreftype import ChildRefType
from gramps.gen.lib.eventtype import EventType
from gramps.gen.lib.nametype import NameType
from gramps.gen.lib.person import Person

from .records import (
    REL_ADOPTED,
    REL_BIRTH,
    REL_FOSTER,
    REL_GUARDIAN,
    REL_RELATED,
    REL_SEALED,
    REL_STEP,
    REL_UNKNOWN,
)

#: RootsMagic ``PersonTable.Sex`` → Gramps gender.
#:
#: RM stores 0 = male, 1 = female, 2 = unknown. Gramps stores
#: ``Person.FEMALE = 0``, ``Person.MALE = 1``, ``Person.UNKNOWN = 2``,
#: ``Person.OTHER = 3`` — so the two orders are not the same and the
#: mapping has to be written out.
SEX_MAP: dict[int, int] = {
    0: Person.MALE,
    1: Person.FEMALE,
    2: Person.UNKNOWN,
}

#: RootsMagic ``NameTable.NameType`` → Gramps ``NameType``.
#:
#: RM's own lookup gives the name's *kind*: 0 = unspecified, 1 = AKA,
#: 2 = Birth, 3 = Immigrant, 4 = Maiden, 5 = Married, 6 = Nickname,
#: 7 = Other Spelling.
#:
#: ``NameType`` says what kind of name a row is, and nothing about
#: which row is the person's primary name — that is
#: ``NameTable.IsPrimary``, and the reader picks the primary by it.
#: The two are separate facts in RootsMagic and reading one as the
#: other loses names.
#:
#: Gramps' vocabulary is Unknown / Custom / "Also Known As" / "Birth
#: Name" / "Married Name" / "Other Name". A kind with no exact
#: counterpart becomes "Also Known As", which is a standard Gramps type
#: and says honestly "this is another name for the same person".
#:
#: A maiden name is the name a person had before marriage, so it is a
#: birth name and not a married one — Gramps' "Married Name" is the
#: name a person took at marriage, which is the other end of it.
NAME_TYPE_MAP: dict[int, int] = {
    0: NameType.AKA,       # unspecified
    1: NameType.AKA,       # AKA
    2: NameType.BIRTH,     # birth
    3: NameType.AKA,       # immigrant
    4: NameType.BIRTH,     # maiden - the name a person had before
                           # marriage, which is a birth name
    5: NameType.MARRIED,   # married
    6: NameType.AKA,       # nickname - Gramps keeps a nickname on the
                           # name itself, and has no nickname name type
    7: NameType.AKA,       # other spelling
}

#: RootsMagic fact-type name (lower case) → Gramps ``EventType``.
#:
#: The keys are RootsMagic's own ``FactTypeTable.Name`` values, lower
#: cased for lookup. The values are Gramps' ``EventType`` constants.
FACT_TYPES: dict[str, int] = {
    "adoption": EventType.ADOPT,
    "adult christen": EventType.ADULT_CHRISTEN,
    "alternate marriage": EventType.MARR_ALT,
    "annulment": EventType.ANNULMENT,
    "bar mitzvah": EventType.BAR_MITZVAH,
    "bas mitzvah": EventType.BAS_MITZVAH,
    "baptism": EventType.BAPTISM,
    "birth": EventType.BIRTH,
    "blessing": EventType.BLESS,
    "burial": EventType.BURIAL,
    "census": EventType.CENSUS,
    "cause of death": EventType.CAUSE_DEATH,
    "christen": EventType.CHRISTEN,
    "confirmation": EventType.CONFIRMATION,
    "cremation": EventType.CREMATION,
    "death": EventType.DEATH,
    "degree": EventType.DEGREE,
    "divorce": EventType.DIVORCE,
    "divorce filing": EventType.DIV_FILING,
    "education": EventType.EDUCATION,
    "elected": EventType.ELECTED,
    "emigration": EventType.EMIGRATION,
    "engagement": EventType.ENGAGEMENT,
    "first communion": EventType.FIRST_COMMUN,
    "graduation": EventType.GRADUATION,
    "immigration": EventType.IMMIGRATION,
    "marriage": EventType.MARRIAGE,
    "marriage banns": EventType.MARR_BANNS,
    "marriage contract": EventType.MARR_CONTR,
    "marriage license": EventType.MARR_LIC,
    "marriage settlement": EventType.MARR_SETTL,
    "medical information": EventType.MED_INFO,
    "military service": EventType.MILITARY_SERV,
    "nobility title": EventType.NOB_TITLE,
    "number of marriages": EventType.NUM_MARRIAGES,
    "occupation": EventType.OCCUPATION,
    "ordination": EventType.ORDINATION,
    "probate": EventType.PROBATE,
    "property": EventType.PROPERTY,
    "religion": EventType.RELIGION,
    "residence": EventType.RESIDENCE,
    "retirement": EventType.RETIREMENT,
    "stillbirth": EventType.STILLBIRTH,
    "will": EventType.WILL,
}

#: RootsMagic ``MultimediaTable.MediaType`` → MIME type.
#:
#: RM's own media kind code: 1 = image, 2 = document, 3 = audio,
#: 4 = video. The four Gramps-side MIME types are the common ones;
#: anything else falls back to a generic binary type rather than
#: guessing wrong.
MEDIA_MIME: dict[int, str] = {
    1: "image/jpeg",
    2: "application/pdf",
    3: "audio/mpeg",
    4: "video/mp4",
}

#: The MIME type used when RootsMagic's media kind is not one of the
#: four it defines.
DEFAULT_MIME = "application/octet-stream"

#: RootsMagic ``ChildTable.RelFather`` / ``RelMother`` → Gramps
#: ``ChildRefType``.
#:
#: RootsMagic gives eight relationship codes, and its own data
#: definition spells out what each one means: 0 = Birth, 1 = Adopted,
#: 2 = Step, 3 = Foster, 4 = Related, 5 = Guardian, 6 = Sealed,
#: 7 = Unknown.
#:
#: Gramps has a built-in for five of them. The other three — Related,
#: Guardian and Sealed — have no Gramps equivalent at all, so they
#: become Gramps *custom* relations carrying RootsMagic's own wording
#: rather than a near-miss built-in type. See :func:`child_relation_for`.
#:
#: The sibling tool ``rm2gramps`` maps those three to "Unknown"
#: instead, on the grounds that a wrong relationship type is worse
#: than an honest "Unknown". Here they are kept apart, because
#: collapsing Related, Guardian and Sealed into one — and into the same
#: thing as RootsMagic's own Unknown — loses what the researcher
#: recorded. Gramps supports a custom relation on a child reference
#: properly: it is shown by name, and it survives a Gramps XML export
#: and re-import.
RELATION_MAP: dict[int, int] = {
    REL_BIRTH: ChildRefType.BIRTH,
    REL_ADOPTED: ChildRefType.ADOPTED,
    REL_STEP: ChildRefType.STEPCHILD,
    REL_FOSTER: ChildRefType.FOSTER,
    REL_UNKNOWN: ChildRefType.UNKNOWN,
}

#: The RootsMagic relationship codes Gramps has no built-in for, and the
#: wording each one carries.
RELATION_CUSTOM: dict[int, str] = {
    REL_RELATED: "Related",
    REL_GUARDIAN: "Guardian",
    REL_SEALED: "Sealed",
}


def event_type_for(rm_name: str) -> EventType:
    """The Gramps event type for a RootsMagic fact-type name.

    A name RootsMagic and Gramps share becomes the Gramps built-in
    type. A name only RootsMagic knows — a researcher's own fact type
    — becomes a Gramps *custom* event type carrying the researcher's
    own wording, so nothing is lost and nothing is mislabelled.

    The lookup is case-insensitive because RootsMagic's fact-type names
    are user-editable and a researcher may have typed "Birth" or
    "BIRTH".
    """
    the_type = EventType()
    key = (rm_name or "").strip().lower()
    builtin = FACT_TYPES.get(key)
    if builtin is not None:
        the_type.set(builtin)
        return the_type
    # A custom type: Gramps keeps the string verbatim.
    the_type.set((EventType.CUSTOM, rm_name or "Unknown"))
    return the_type


def name_type_for(rm_name_type: int) -> NameType:
    """The Gramps name type for a RootsMagic ``NameType``."""
    the_type = NameType()
    the_type.set(NAME_TYPE_MAP.get(rm_name_type, NameType.AKA))
    return the_type


def gender_for(rm_sex: int) -> int:
    """The Gramps gender constant for a RootsMagic ``Sex`` value."""
    return SEX_MAP.get(rm_sex, Person.UNKNOWN)


def mime_for(rm_media_type: int) -> str:
    """The MIME type for a RootsMagic media kind."""
    return MEDIA_MIME.get(rm_media_type, DEFAULT_MIME)


def child_relation_for(rm_relation: int) -> ChildRefType:
    """The Gramps child relation for a RootsMagic relationship code.

    A code Gramps has a built-in for becomes that built-in. A code only
    RootsMagic knows — Related, Guardian, Sealed — becomes a Gramps
    *custom* relation carrying RootsMagic's own wording, so nothing is
    lost and nothing is mislabelled.

    A code this importer does not recognise becomes ``UNKNOWN``: the
    reader counts those, so the import report says how many there were
    rather than the number quietly differing from what RootsMagic holds.
    """
    relation = ChildRefType()
    builtin = RELATION_MAP.get(rm_relation)
    if builtin is not None:
        relation.set(builtin)
        return relation
    custom = RELATION_CUSTOM.get(rm_relation)
    if custom is not None:
        relation.set((ChildRefType.CUSTOM, custom))
        return relation
    relation.set(ChildRefType.UNKNOWN)
    return relation
