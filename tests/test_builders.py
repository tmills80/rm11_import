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

"""RootsMagic records → Gramps objects."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from gramps.gen.lib.childreftype import ChildRefType
from gramps.gen.lib.date import Date
from gramps.gen.lib.eventtype import EventType
from gramps.gen.lib.familyreltype import FamilyRelType
from gramps.gen.lib.nametype import NameType
from gramps.gen.lib.notetype import NoteType
from gramps.gen.lib.person import Person
from gramps.gen.lib.repotype import RepositoryType
from gramps.gen.lib.styledtexttagtype import StyledTextTagType

from rmimport.builders import (
    Context,
    build_citation,
    build_event,
    build_family,
    build_media,
    build_note,
    build_person,
    build_place,
    build_repository,
    build_source,
)
from rmimport.grampsdate import to_gramps_date
from rmimport.handles import (
    OWNER_CITATION,
    OWNER_EVENT,
    OWNER_FAMILY,
    OWNER_PERSON,
    OWNER_PLACE,
    OWNER_REPOSITORY,
    OWNER_SOURCE,
    Handles,
)
from rmimport.importer import mint_handles
from rmimport.mapping import child_relation_for, name_type_for
from rmimport.reader import read_tree
from rmimport.records import (
    REL_ADOPTED,
    REL_BIRTH,
    REL_FOSTER,
    REL_GUARDIAN,
    REL_RELATED,
    REL_SEALED,
    REL_STEP,
    REL_UNKNOWN,
    NoteRecord,
)
from rmimport.rmdate import RmDate, parse_date

from .fixture import build_rmtree


class BuilderTestCase(unittest.TestCase):
    """Shared setup: a read tree, its handles, and a build context."""

    @classmethod
    def setUpClass(cls):
        cls._dir = tempfile.TemporaryDirectory(prefix="rm11_import_test_")
        cls.path = build_rmtree(Path(cls._dir.name) / "fixture.rmtree")
        cls.tree = read_tree(cls.path)

        cls.handles = Handles()
        # The same handles the importer mints, so that the builders
        # are exercised with the handles they really get.
        mint_handles(cls.handles, cls.tree)

        notes_by_owner = {}
        for note in cls.tree.notes:
            handle = cls.handles.note_handle(note.note_type, note.text)
            for owner_type, owner_id in note.owners:
                notes_by_owner.setdefault((owner_type, owner_id), []).append(handle)

        cls.ctx = Context(
            handles=cls.handles,
            events={event.event_id: event for event in cls.tree.events},
            notes={key: tuple(value) for key, value in notes_by_owner.items()},
        )

    @classmethod
    def tearDownClass(cls):
        cls._dir.cleanup()

    def record(self, records, attr, value):
        """The one record with ``attr == value``."""
        return next(r for r in records if getattr(r, attr) == value)

    def attribute_values(self, obj):
        """The values of the attributes on an object."""
        return [attr.get_value() for attr in obj.get_attribute_list()]

    def attribute_types(self, obj):
        """The type names of the attributes on an object."""
        return [str(attr.get_type()) for attr in obj.get_attribute_list()]


class TestPerson(BuilderTestCase):
    """A RootsMagic person → a Gramps person."""

    def test_identity(self):
        record = self.record(self.tree.people, "person_id", 1)
        person = build_person(record, self.ctx)
        self.assertEqual(person.handle, self.handles.person[1])
        self.assertEqual(person.get_primary_name().get_first_name(), "John")
        self.assertEqual(person.get_primary_name().get_surname(), "Smith")
        self.assertEqual(person.get_primary_name().get_suffix(), "Sr.")
        self.assertEqual(person.get_primary_name().get_nick_name(), "Johnny")

    def test_gender(self):
        male = build_person(self.record(self.tree.people, "person_id", 1), self.ctx)
        self.assertEqual(male.get_gender(), Person.MALE)
        female = build_person(self.record(self.tree.people, "person_id", 2), self.ctx)
        self.assertEqual(female.get_gender(), Person.FEMALE)
        unknown = build_person(self.record(self.tree.people, "person_id", 4), self.ctx)
        self.assertEqual(unknown.get_gender(), Person.UNKNOWN)

    def test_privacy(self):
        private = build_person(self.record(self.tree.people, "person_id", 4), self.ctx)
        self.assertTrue(private.get_privacy())
        ordinary = build_person(self.record(self.tree.people, "person_id", 1), self.ctx)
        self.assertFalse(ordinary.get_privacy())

    def test_alternate_names(self):
        person = build_person(self.record(self.tree.people, "person_id", 2), self.ctx)
        alternates = person.get_alternate_names()
        self.assertEqual(len(alternates), 1)
        self.assertEqual(alternates[0].get_surname(), "Smith")
        # RootsMagic NameType 0 is "unspecified", so the name's kind
        # does not say it is a married name - only that it is another
        # name for the same person.
        self.assertEqual(alternates[0].get_type(), NameType.AKA)

    def test_a_maiden_name_is_a_birth_name(self):
        # RootsMagic NameType 4 is a maiden name: the name a person
        # had before marriage. Gramps has no maiden name, and its
        # "Married Name" is the other end of the same change of name -
        # the name a person took at marriage. A maiden name is
        # therefore a birth name.
        person = build_person(self.record(self.tree.people, "person_id", 3), self.ctx)
        alternates = person.get_alternate_names()
        self.assertEqual(len(alternates), 1)
        self.assertEqual(alternates[0].get_surname(), "Jones")
        self.assertEqual(alternates[0].get_type(), NameType.BIRTH)

    def test_the_primary_name_is_a_birth_name(self):
        # Gramps' own convention, and what Gramps' exporter writes.
        person = build_person(self.record(self.tree.people, "person_id", 1), self.ctx)
        self.assertEqual(person.get_primary_name().get_type(), NameType.BIRTH)

    def test_every_rootsmagic_name_kind_reaches_gramps(self):
        # RootsMagic's lookup: 0 unspecified, 1 AKA, 2 Birth,
        # 3 Immigrant, 4 Maiden, 5 Married, 6 Nickname, 7 Other Spelling.
        for code, expected in (
            (0, NameType.AKA),
            (1, NameType.AKA),
            (2, NameType.BIRTH),
            (3, NameType.AKA),
            (4, NameType.BIRTH),
            (5, NameType.MARRIED),
            (6, NameType.AKA),
            (7, NameType.AKA),
        ):
            with self.subTest(code=code):
                self.assertEqual(name_type_for(code), expected)

    def test_birth_and_death_references(self):
        person = build_person(self.record(self.tree.people, "person_id", 1), self.ctx)
        birth = person.get_birth_ref()
        death = person.get_death_ref()
        self.assertIsNotNone(birth)
        self.assertIsNotNone(death)
        self.assertEqual(birth.get_reference_handle(), self.handles.event[1])
        self.assertEqual(death.get_reference_handle(), self.handles.event[3])

    def test_family_links(self):
        john = build_person(self.record(self.tree.people, "person_id", 1), self.ctx)
        self.assertEqual(john.get_family_handle_list(), [self.handles.family[1]])
        anne = build_person(self.record(self.tree.people, "person_id", 3), self.ctx)
        self.assertEqual(anne.get_parent_family_handle_list(), [self.handles.family[1]])

    def test_citation_note_and_media(self):
        person = build_person(self.record(self.tree.people, "person_id", 1), self.ctx)
        self.assertEqual(person.get_citation_list(), [self.handles.citation[1]])
        self.assertTrue(person.get_note_list())
        self.assertEqual(
            [ref.get_reference_handle() for ref in person.get_media_list()],
            [self.handles.media[1]],
        )

    def test_rootsmagic_uuid_is_kept(self):
        person = build_person(self.record(self.tree.people, "person_id", 1), self.ctx)
        values = [attr.get_value() for attr in person.get_attribute_list()]
        self.assertIn("RM-UUID-1", values)
        types = [str(attr.get_type()) for attr in person.get_attribute_list()]
        self.assertIn("_UID", types)


class TestFamily(BuilderTestCase):
    """A RootsMagic family → a Gramps family."""

    def test_parents_and_relationship(self):
        family = build_family(self.tree.families[0], self.ctx)
        self.assertEqual(family.get_relationship(), FamilyRelType.MARRIED)
        self.assertEqual(family.get_father_handle(), self.handles.person[1])
        self.assertEqual(family.get_mother_handle(), self.handles.person[2])

    def test_children(self):
        family = build_family(self.tree.families[0], self.ctx)
        children = family.get_child_ref_list()
        self.assertEqual(len(children), 1)
        self.assertEqual(children[0].get_reference_handle(), self.handles.person[3])
        self.assertEqual(children[0].get_father_relation(), ChildRefType.BIRTH)
        self.assertEqual(children[0].get_mother_relation(), ChildRefType.BIRTH)

    def test_every_rootsmagic_relation_code_reaches_gramps(self):
        """RootsMagic's relationship codes → Gramps' child relations.

        RootsMagic writes 0 for Birth, so a code read as a yes/no
        turns every ordinary biological child into "no relationship" —
        and an adopted child into a biological one.
        """
        for code, expected in (
            (REL_BIRTH, ChildRefType.BIRTH),
            (REL_ADOPTED, ChildRefType.ADOPTED),
            (REL_STEP, ChildRefType.STEPCHILD),
            (REL_FOSTER, ChildRefType.FOSTER),
            (REL_UNKNOWN, ChildRefType.UNKNOWN),
        ):
            with self.subTest(code=code):
                relation = child_relation_for(code)
                self.assertEqual(relation, expected)

    def test_a_rootsmagic_relation_gramps_has_no_name_for_keeps_its_wording(self):
        # Related, Guardian and Sealed have no Gramps equivalent, so
        # they become custom relations carrying RootsMagic's own words
        # rather than a near-miss built-in type.
        for code, wording in (
            (REL_RELATED, "Related"),
            (REL_GUARDIAN, "Guardian"),
            (REL_SEALED, "Sealed"),
        ):
            with self.subTest(code=code):
                relation = child_relation_for(code)
                self.assertTrue(relation.is_custom())
                self.assertEqual(relation.string, wording)

    def test_an_unrecognised_relation_code_is_not_guessed_at(self):
        relation = child_relation_for(99)
        self.assertEqual(relation, ChildRefType.UNKNOWN)

    def test_the_family_child_refs_carry_the_relation(self):
        # The relation is on the family's child reference, which is
        # where Gramps keeps it — not on the person.
        family = build_family(self.tree.families[0], self.ctx)
        reference = family.get_child_ref_list()[0]
        self.assertEqual(reference.get_father_relation(), ChildRefType.BIRTH)
        self.assertEqual(reference.get_mother_relation(), ChildRefType.BIRTH)

    def test_family_event_has_the_family_role(self):
        family = build_family(self.tree.families[0], self.ctx)
        refs = family.get_event_ref_list()
        self.assertEqual(len(refs), 1)
        self.assertEqual(refs[0].get_reference_handle(), self.handles.event[4])

    def test_rootsmagic_id_is_kept(self):
        family = build_family(self.tree.families[0], self.ctx)
        self.assertIn("Family:1", self.attribute_values(family))
        self.assertIn("_RMID", self.attribute_types(family))


class TestEvent(BuilderTestCase):
    """A RootsMagic event → a Gramps event."""

    def test_type_and_description(self):
        event = build_event(self.record(self.tree.events, "event_id", 1), self.ctx)
        self.assertEqual(event.get_type(), EventType.BIRTH)
        self.assertEqual(event.get_description(), "Born at home")

    def test_custom_fact_type_keeps_the_researchers_wording(self):
        event = build_event(self.record(self.tree.events, "event_id", 5), self.ctx)
        self.assertTrue(event.get_type().is_custom())
        self.assertEqual(str(event.get_type()), "Emigrated")

    def test_date(self):
        event = build_event(self.record(self.tree.events, "event_id", 1), self.ctx)
        date = event.get_date_object()
        self.assertEqual(date.get_year(), 1900)
        self.assertEqual(date.get_month(), 1)
        self.assertEqual(date.get_day(), 1)

    def test_date_before(self):
        event = build_event(self.record(self.tree.events, "event_id", 3), self.ctx)
        date = event.get_date_object()
        self.assertEqual(date.get_modifier(), date.MOD_BEFORE)
        self.assertEqual(date.get_year(), 1980)

    def test_date_range(self):
        event = build_event(self.record(self.tree.events, "event_id", 2), self.ctx)
        date = event.get_date_object()
        self.assertEqual(date.get_modifier(), date.MOD_RANGE)
        self.assertEqual(date.get_year(), 1920)
        self.assertEqual(date.get_stop_year(), 1930)

    def test_an_event_with_no_date_gets_an_empty_date(self):
        # RootsMagic records plenty of events with no date at all.
        # Gramps' Date.set() refuses an all-zero value, so the
        # converter has to leave the empty date alone — and the import
        # must not fall over it.
        event = build_event(self.record(self.tree.events, "event_id", 7), self.ctx)
        date = event.get_date_object()
        self.assertTrue(date.is_empty())

    def test_a_double_dated_year_keeps_its_slash(self):
        # RootsMagic writes 1675/6 for a year that runs into the next
        # one; Gramps holds that as a double date.
        event = build_event(self.record(self.tree.events, "event_id", 8), self.ctx)
        date = event.get_date_object()
        self.assertEqual(date.get_year(), 1675)
        self.assertEqual(date.get_month(), 2)
        self.assertEqual(date.get_day(), 15)
        self.assertTrue(date.get_slash())

    def test_a_quaker_date_becomes_the_gregorian_date_it_falls_on(self):
        # RootsMagic writes "12da 11mo 1588"; the Quaker year began in
        # March, so that is 12 January 1589.
        event = build_event(self.record(self.tree.events, "event_id", 9), self.ctx)
        date = event.get_date_object()
        self.assertEqual(date.get_year(), 1589)
        self.assertEqual(date.get_month(), 1)
        self.assertEqual(date.get_day(), 12)
        self.assertEqual(date.get_text(), "12da 11mo 1588")

    def test_a_quarter_date_gets_no_month(self):
        # Gramps has no quarter, so only the year comes across and the
        # quarter stays in the text.
        event = build_event(self.record(self.tree.events, "event_id", 10), self.ctx)
        date = event.get_date_object()
        self.assertEqual(date.get_year(), 2014)
        self.assertEqual(date.get_month(), 0)
        self.assertEqual(date.get_day(), 0)
        self.assertEqual(date.get_text(), "Q1 2014")

    def test_a_day_with_no_month_is_kept(self):
        event = build_event(self.record(self.tree.events, "event_id", 11), self.ctx)
        date = event.get_date_object()
        self.assertEqual(date.get_year(), 1921)
        self.assertEqual(date.get_month(), 0)
        self.assertEqual(date.get_day(), 13)

    def test_the_second_end_of_a_range_keeps_its_own_qualifier(self):
        event = build_event(self.record(self.tree.events, "event_id", 12), self.ctx)
        date = event.get_date_object()
        self.assertEqual(date.get_modifier(), date.MOD_RANGE)
        self.assertEqual(date.get_year(), 1859)
        self.assertEqual(date.get_stop_year(), 1955)
        self.assertEqual(date.get_text(), "bet 1859 and abt 1955")

    def test_place_is_the_site_when_there_is_one(self):
        event = build_event(self.record(self.tree.events, "event_id", 1), self.ctx)
        # The site (place detail) is more specific than the place.
        self.assertEqual(event.get_place_handle(), self.handles.place[3])

    def test_rootsmagic_id_is_kept(self):
        event = build_event(self.record(self.tree.events, "event_id", 1), self.ctx)
        self.assertIn("Event:1", self.attribute_values(event))
        self.assertIn("_RMID", self.attribute_types(event))


class TestPlace(BuilderTestCase):
    """A RootsMagic place → a Gramps place."""

    def test_title_and_name(self):
        place = build_place(self.record(self.tree.places, "place_id", 1), self.ctx)
        self.assertEqual(place.get_title(), "Bristol, England")
        self.assertEqual(place.get_name().get_value(), "Bristol, England")

    def test_coordinates(self):
        place = build_place(self.record(self.tree.places, "place_id", 1), self.ctx)
        self.assertAlmostEqual(float(place.get_latitude()), 5.1507, places=4)
        self.assertAlmostEqual(float(place.get_longitude()), -0.0272, places=4)

    def test_place_detail_is_enclosed_by_its_place(self):
        detail = build_place(self.record(self.tree.places, "place_id", 3), self.ctx)
        refs = detail.get_placeref_list()
        self.assertEqual(len(refs), 1)
        self.assertEqual(refs[0].get_reference_handle(), self.handles.place[1])


class TestSource(BuilderTestCase):
    """A RootsMagic source → a Gramps source."""

    def test_title(self):
        source = build_source(self.tree.sources[0], self.ctx)
        self.assertEqual(source.get_title(), "Bristol Parish Register")

    def test_repository_reference(self):
        source = build_source(self.tree.sources[0], self.ctx)
        refs = source.get_reporef_list()
        self.assertEqual(len(refs), 1)
        self.assertEqual(refs[0].get_reference_handle(), self.handles.repository[1])

    def test_notes(self):
        source = build_source(self.tree.sources[0], self.ctx)
        self.assertTrue(source.get_note_list())

    def test_the_rendered_bibliography_reaches_the_source_as_a_note(self):
        # The bibliography is the source's own entry in a report's list
        # of sources, so it hangs off the source.
        source = build_source(self.tree.sources[0], self.ctx)
        content = [
            note
            for note in self.tree.notes
            if (OWNER_SOURCE, 1) in note.owners and note.note_type == "Source Note"
        ]
        texts = [note.text for note in content]
        self.assertIn(
            "Bibliography: Bristol Parish Office. <i>Bristol : City Press, 1851</i>.",
            texts,
        )
        handles = source.get_note_list()
        for note in content:
            handle = self.handles.note_handle(note.note_type, note.text)
            self.assertIn(handle, handles)

    def test_the_detail_fields_become_attributes(self):
        # RootsMagic's source template asks for a set of fields, and
        # each one the researcher filled in becomes an attribute of its
        # own, carrying the template's own field name.
        source = build_source(self.tree.sources[0], self.ctx)
        types = self.attribute_types(source)
        self.assertIn("Author", types)
        self.assertIn("Publication", types)
        values = dict(zip(types, self.attribute_values(source)))
        self.assertEqual(values["Author"], "Bristol Parish Office")
        self.assertEqual(values["Publication"], "Bristol : City Press, 1851")

    def test_a_field_value_holding_markup_arrives_as_plain_text(self):
        # A Gramps attribute cannot carry styling, so RootsMagic's
        # markup is resolved to plain text rather than left as a
        # literal tag in the value.
        source = build_source(self.tree.sources[0], self.ctx)
        types = self.attribute_types(source)
        values = dict(zip(types, self.attribute_values(source)))
        self.assertEqual(values["Note"], "a bold remark")

    def test_rootsmagic_id_is_kept(self):
        source = build_source(self.tree.sources[0], self.ctx)
        self.assertIn("Source:1", self.attribute_values(source))
        self.assertIn("_RMID", self.attribute_types(source))


class TestCitation(BuilderTestCase):
    """A RootsMagic citation → a Gramps citation."""

    def test_points_at_its_source(self):
        citation = build_citation(self.tree.citations[0], self.ctx)
        self.assertIsNotNone(citation)
        self.assertEqual(citation.get_reference_handle(), self.handles.source[1])

    def test_page(self):
        citation = build_citation(self.tree.citations[0], self.ctx)
        # The page is the citation's own page reference, read out of
        # the RootsMagic detail fields — not the citation's separate
        # reference number.
        self.assertEqual(citation.get_page(), "p. 295")

    def test_the_detail_fields_become_attributes(self):
        # RootsMagic's citation template asks for a set of fields, and
        # each one the researcher filled in becomes an attribute of its
        # own, carrying the template's own field name.
        citation = build_citation(self.tree.citations[0], self.ctx)
        types = self.attribute_types(citation)
        self.assertIn("Page", types)
        self.assertIn("AccessDate", types)
        values = dict(zip(types, self.attribute_values(citation)))
        self.assertEqual(values["Page"], "p. 295")
        self.assertEqual(values["AccessDate"], "12 Feb 2012")

    def test_a_field_value_holding_markup_arrives_as_plain_text(self):
        citation = build_citation(self.tree.citations[0], self.ctx)
        types = self.attribute_types(citation)
        values = dict(zip(types, self.attribute_values(citation)))
        self.assertEqual(values["ItemOfInterest"], "the parish entry")

    def test_the_citation_content_reaches_the_citation_as_notes(self):
        citation = build_citation(self.tree.citations[0], self.ctx)
        handles = citation.get_note_list()
        content = [
            note
            for note in self.tree.notes
            if (OWNER_CITATION, 1) in note.owners and note.note_type == "Citation"
        ]
        for note in content:
            handle = self.handles.note_handle(note.note_type, note.text)
            self.assertIn(handle, handles)
        texts = [note.text for note in content]
        self.assertIn("Citation name: Bristol 1851", texts)
        self.assertIn("Detail Ref#: folio 12", texts)
        self.assertIn(
            "Page: p. 295; AccessDate: 12 Feb 2012; "
            "ItemOfInterest: the <b>parish</b> entry",
            texts,
        )

    def test_the_citation_content_note_keeps_its_styling(self):
        # The note is built the way every other note is, so the
        # RootsMagic markup in a detail field keeps its style.
        content = next(
            note
            for note in self.tree.notes
            if (OWNER_CITATION, 1) in note.owners
            and note.note_type == "Citation"
            and note.text.startswith("Page:")
        )
        note = build_note(
            content, self.handles.note_handle(content.note_type, content.text)
        )
        self.assertIn("the parish entry", note.get())
        tags = note.get_styledtext().get_tags()
        self.assertEqual(len(tags), 1)
        self.assertEqual(tags[0].name, StyledTextTagType.BOLD)

    def test_the_rendered_footnote_reaches_the_citation_as_a_note(self):
        # RootsMagic stored no footnote for this citation, so what the
        # citation carries is the rendering worked out from the source
        # template and the fields the citation holds.
        citation = build_citation(self.tree.citations[0], self.ctx)
        content = [
            note
            for note in self.tree.notes
            if (OWNER_CITATION, 1) in note.owners and note.note_type == "Citation"
        ]
        texts = [note.text for note in content]
        self.assertIn(
            "Footnote: Bristol Parish Office, <i>Bristol : City Press, 1851</i> p. 295",
            texts,
        )
        handles = citation.get_note_list()
        for note in content:
            handle = self.handles.note_handle(note.note_type, note.text)
            self.assertIn(handle, handles)

    def test_a_citation_with_no_source_is_refused(self):
        from rmimport.records import CitationRecord

        orphan = CitationRecord(citation_id=99, source_id=0)
        self.assertIsNone(build_citation(orphan, self.ctx))

    def test_rootsmagic_id_is_kept(self):
        citation = build_citation(self.tree.citations[0], self.ctx)
        self.assertIn("Citation:1", self.attribute_values(citation))
        self.assertIn("_RMID", self.attribute_types(citation))


class TestMedia(BuilderTestCase):
    """A RootsMagic media row → a Gramps media object."""

    def test_path_and_mime(self):
        media = build_media(self.tree.media[0], self.ctx)
        self.assertEqual(media.get_path(), "C:/photos/john.jpg")
        self.assertEqual(media.get_mime_type(), "image/jpeg")

    def test_description(self):
        media = build_media(self.tree.media[0], self.ctx)
        self.assertEqual(media.get_description(), "A portrait of John")

    def test_media_with_no_file_is_refused(self):
        from rmimport.records import MediaRecord

        orphan = MediaRecord(media_id=99, media_type=1)
        self.assertIsNone(build_media(orphan, self.ctx))

    def test_a_media_item_with_no_date_gets_an_empty_date(self):
        media = build_media(
            self.record(self.tree.media, "media_id", 2),
            self.ctx,
        )
        self.assertTrue(media.get_date_object().is_empty())

    def test_a_media_item_with_a_date_keeps_it(self):
        media = build_media(self.tree.media[0], self.ctx)
        date = media.get_date_object()
        self.assertEqual(date.get_year(), 1900)

    def test_rootsmagic_id_is_kept(self):
        media = build_media(self.tree.media[0], self.ctx)
        self.assertIn("Media:1", self.attribute_values(media))
        self.assertIn("_RMID", self.attribute_types(media))


class TestRepository(BuilderTestCase):
    """A RootsMagic address → a Gramps repository."""

    def test_name_and_type(self):
        repository = build_repository(self.tree.repositories[0], self.ctx)
        self.assertEqual(repository.get_name(), "Bristol Archives")
        self.assertEqual(repository.get_type(), RepositoryType.WEBSITE)

    def test_address(self):
        repository = build_repository(self.tree.repositories[0], self.ctx)
        addresses = repository.get_address_list()
        self.assertEqual(len(addresses), 1)
        self.assertEqual(addresses[0].get_city(), "Bristol")
        self.assertEqual(addresses[0].get_postal_code(), "BS1 4DJ")

    def test_urls(self):
        repository = build_repository(self.tree.repositories[0], self.ctx)
        paths = [url.get_path() for url in repository.get_url_list()]
        self.assertIn("https://example.org/archives", paths)
        self.assertIn("mailto:archive@example.org", paths)


class TestNote(BuilderTestCase):
    """RootsMagic markup → a Gramps note."""

    def test_type(self):
        record = self.record(self.tree.notes, "note_type", "Person Note")
        note = build_note(record, self.handles.note_handle("Person Note", record.text))
        self.assertEqual(note.get_type(), NoteType.PERSON)

    def test_markup_becomes_styled_text(self):
        record = self.record(self.tree.notes, "note_type", "Person Note")
        note = build_note(record, self.handles.note_handle("Person Note", record.text))
        self.assertEqual(note.get(), "John's own note")
        tags = note.get_styledtext().get_tags()
        self.assertEqual(len(tags), 1)
        self.assertEqual(tags[0].name, StyledTextTagType.BOLD)
        self.assertEqual(tags[0].ranges, [(7, 10)])

    def test_italic_markup(self):
        record = self.record(self.tree.notes, "note_type", "Event Note")
        note = build_note(record, self.handles.note_handle("Event Note", record.text))
        self.assertEqual(note.get(), "An event note")
        tags = note.get_styledtext().get_tags()
        self.assertEqual(tags[0].name, StyledTextTagType.ITALIC)

    def test_a_repository_note_is_the_built_in_type(self):
        # "Repository Note" is one of Gramps' own note types. A name
        # that is not in its table arrives as a custom type instead.
        record = NoteRecord(note_type="Repository Note", text="A note")
        handle = self.handles.note_handle(record.note_type, record.text)
        note = build_note(record, handle)
        self.assertEqual(note.get_type().string, "Repository Note")
        self.assertFalse(note.get_type().is_custom())

    def test_two_links_keep_their_own_addresses(self):
        # A Gramps tag carries one value over every range it holds, so
        # two links to two addresses need a tag each. One tag for both
        # would send the first link to the second one's address.
        record = NoteRecord(
            note_type="Person Note",
            text='see <a href="http://one.example/x">one</a> and '
            '<a href="http://two.example/y">two</a>',
        )
        handle = self.handles.note_handle(record.note_type, record.text)
        note = build_note(record, handle)
        tags = note.get_styledtext().get_tags()
        self.assertEqual(len(tags), 2)
        self.assertEqual(
            [(tag.value, tag.ranges) for tag in tags],
            [
                ("http://one.example/x", [(4, 7)]),
                ("http://two.example/y", [(12, 15)]),
            ],
        )

    def test_two_links_to_one_address_share_a_tag(self):
        record = NoteRecord(
            note_type="Person Note",
            text='see <a href="http://one.example/x">one</a> and '
            '<a href="http://one.example/x">two</a>',
        )
        handle = self.handles.note_handle(record.note_type, record.text)
        note = build_note(record, handle)
        tags = note.get_styledtext().get_tags()
        self.assertEqual(len(tags), 1)
        self.assertEqual(tags[0].value, "http://one.example/x")
        self.assertEqual(tags[0].ranges, [(4, 7), (12, 15)])

    def test_the_note_carries_the_handle_its_owners_point_at(self):
        # A note added without a handle is given a fresh one by the
        # database, and then nothing points at it.
        record = self.record(self.tree.notes, "note_type", "Person Note")
        handle = self.handles.note_handle("Person Note", record.text)
        note = build_note(record, handle)
        self.assertEqual(note.handle, handle)
        self.assertIn(handle, self.handles.note.values())


class TestDateConversion(unittest.TestCase):
    """The RootsMagic date → Gramps date conversion, on its own."""

    def test_a_day_that_does_not_exist_does_not_stop_the_import(self):
        # Gramps refuses 30 February outright. One such date must not
        # bring the whole import down, so the day is dropped and the
        # words stay.
        date = to_gramps_date(RmDate(year=1589, month=2, day=30, text="30 Feb 1589"))
        self.assertEqual(date.get_year(), 1589)
        self.assertEqual(date.get_month(), 2)
        self.assertEqual(date.get_day(), 0)
        self.assertEqual(date.get_text(), "30 Feb 1589")

    def test_a_quarter_date_gets_the_year_and_nothing_else(self):
        date = to_gramps_date(RmDate(year=2014, quarter=1, text="Q1 2014"))
        self.assertEqual(date.get_year(), 2014)
        self.assertEqual(date.get_month(), 0)
        self.assertEqual(date.get_day(), 0)
        self.assertEqual(date.get_text(), "Q1 2014")

    def test_a_date_with_no_year_at_all_is_empty(self):
        date = to_gramps_date(RmDate())
        self.assertTrue(date.is_empty())

    def test_a_range_with_no_end_does_not_carry_a_nonsense_year(self):
        # RootsMagic leaves the second date's bits empty when it
        # records no second date, and empty bits read back as ten
        # thousand years before the present. Gramps would take that
        # for the end of the range.
        date = to_gramps_date(parse_date("", (1920 + 10000) << 49 | 15))
        self.assertEqual(date.get_year(), 1920)
        self.assertEqual(date.get_stop_ymd(), (0, 0, 0))

    def test_a_date_read_from_the_sort_date_alone_is_not_ten_thousand_years_ago(self):
        date = to_gramps_date(parse_date("", 15))
        self.assertTrue(date.is_empty())

    def test_an_unknown_modifier_is_dropped_and_the_date_says_so(self):
        # Gramps has no modifier the importer cannot read, so the
        # modifier is dropped. The date says so in its text.
        date = to_gramps_date(
            parse_date("", (1900 + 10000) << 49 | (5 << 45) | (1 << 39) | 33)
        )
        self.assertEqual(date.get_year(), 1900)
        self.assertEqual(date.get_modifier(), Date.MOD_NONE)
        self.assertEqual(date.get_text(), "[unknown modifier] 1 May 1900")

    def test_an_unknown_date_code_modifier_is_dropped_and_the_date_says_so(self):
        date = to_gramps_date(parse_date("DZ+19000501..+00000000.."))
        self.assertEqual(date.get_year(), 1900)
        self.assertEqual(date.get_modifier(), Date.MOD_NONE)
        self.assertEqual(date.get_text(), "[unknown modifier] 1 May 1900")


if __name__ == "__main__":
    unittest.main()
