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

"""The whole import, end to end, into a real Gramps database."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from gramps.gen.lib.childreftype import ChildRefType
from gramps.gen.lib.date import Date
from gramps.gen.lib.nametype import NameType
from gramps.gen.lib.styledtexttagtype import StyledTextTagType
from gramps.gen.user import User
from gramps.plugins.db.dbapi.sqlite import SQLite

import Rm11Import
import rmimport.importer
from rmimport.importer import Rm11Importer, report_labels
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
)

from .fixture import RELATION_NAMES, RELATION_PAIRS, build_relation_tree, build_rmtree


def make_tree(directory):
    """An empty Gramps tree, backed by SQLite, in ``directory``."""
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    database = SQLite()
    database.load(directory)
    return database


class ImportTestCase(unittest.TestCase):
    """A temporary Gramps tree, and the RootsMagic file to import."""

    def setUp(self):
        self._dir = tempfile.TemporaryDirectory(prefix="rm11_import_e2e_")
        self.rmtree_path = build_rmtree(Path(self._dir.name) / "fixture.rmtree")
        self.db_dir = Path(self._dir.name) / "grampsdb"
        self.db = make_tree(self.db_dir)

    def tearDown(self):
        self.db.close()
        self._dir.cleanup()

    def event_by_rmid(self, rmid):
        """The imported event carrying a RootsMagic id."""
        for handle in self.db.get_event_handles():
            event = self.db.get_event_from_handle(handle)
            values = [attr.get_value() for attr in event.get_attribute_list()]
            if rmid in values:
                return event
        return None

    def media_by_path(self, path):
        """The imported media item with a given path."""
        for handle in self.db.get_media_handles():
            media = self.db.get_media_from_handle(handle)
            if media.get_path() == path:
                return media
        return None


class TestImportIntoDatabase(ImportTestCase):
    """Everything lands in the tree, and it all points at each other."""

    def setUp(self):
        super().setUp()
        self.tree = read_tree(self.rmtree_path)
        self.info = Rm11Importer(self.db, self.tree, User()).run()

    def test_counts(self):
        self.assertEqual(self.db.get_number_of_people(), 4)
        self.assertEqual(self.db.get_number_of_families(), 1)
        self.assertEqual(self.db.get_number_of_events(), 12)
        # The duplicate place was collapsed into its master.
        self.assertEqual(self.db.get_number_of_places(), 2)
        self.assertEqual(self.db.get_number_of_sources(), 1)
        self.assertEqual(self.db.get_number_of_citations(), 1)
        self.assertEqual(self.db.get_number_of_media(), 2)
        self.assertEqual(self.db.get_number_of_repositories(), 1)

    def test_report_counts(self):
        self.assertEqual(self.info.counts["People"], 4)
        self.assertEqual(self.info.counts["Families"], 1)
        self.assertEqual(self.info.counts["Events"], 12)
        self.assertEqual(self.info.counts["Places"], 2)

    def test_report_is_shaped_for_the_statistics_dialog(self):
        report = self.info.info_text()
        self.assertIsInstance(report, list)
        self.assertTrue(report)
        self.assertIsInstance(report[0], str)
        self.assertIsInstance(report[1], list)

    def test_people_are_in_the_tree(self):
        people = [
            self.db.get_person_from_handle(h) for h in self.db.get_person_handles()
        ]
        names = {p.get_primary_name().get_surname() for p in people}
        self.assertIn("Smith", names)
        self.assertIn("Jones", names)

    def test_a_person_carries_their_rootsmagic_uuid(self):
        people = [
            self.db.get_person_from_handle(h) for h in self.db.get_person_handles()
        ]
        john = next(
            p for p in people if p.get_primary_name().get_first_name() == "John"
        )
        values = [attr.get_value() for attr in john.get_attribute_list()]
        self.assertIn("RM-UUID-1", values)

    def test_the_rootsmagic_id_survives_the_write(self):
        # The attribute has to survive the trip to disk, not just exist
        # in the object the builder handed over.
        events = [self.db.get_event_from_handle(h) for h in self.db.get_event_handles()]
        birth = next(e for e in events if e.get_type() == e.type.BIRTH)
        values = [attr.get_value() for attr in birth.get_attribute_list()]
        self.assertTrue(any(value.startswith("Event:") for value in values))

    def test_the_source_carries_its_rootsmagic_id(self):
        source = self.db.get_source_from_handle(self.db.get_source_handles()[0])
        values = [attr.get_value() for attr in source.get_attribute_list()]
        self.assertIn("Source:1", values)

    def test_a_person_references_their_events(self):
        people = [
            self.db.get_person_from_handle(h) for h in self.db.get_person_handles()
        ]
        john = next(
            p for p in people if p.get_primary_name().get_first_name() == "John"
        )
        birth = self.db.get_event_from_handle(
            john.get_birth_ref().get_reference_handle()
        )
        self.assertIsNotNone(birth)
        self.assertEqual(birth.get_type(), birth.type.BIRTH)

    def test_the_family_points_at_real_people(self):
        family = self.db.get_family_from_handle(self.db.get_family_handles()[0])
        father = self.db.get_person_from_handle(family.get_father_handle())
        mother = self.db.get_person_from_handle(family.get_mother_handle())
        self.assertIsNotNone(father)
        self.assertIsNotNone(mother)
        self.assertEqual(father.get_primary_name().get_first_name(), "John")
        self.assertEqual(mother.get_primary_name().get_first_name(), "Mary")

    def test_the_child_is_a_child_of_the_family(self):
        # The person carries the family in their parent-family list —
        # the link Gramps uses to show who a person's parents are.
        people = {
            self.db.get_person_from_handle(handle)
            .get_primary_name()
            .get_first_name(): handle
            for handle in self.db.get_person_handles()
        }
        anne = self.db.get_person_from_handle(people["Anne"])
        self.assertEqual(
            anne.get_parent_family_handle_list(),
            list(self.db.get_family_handles()),
        )

    def test_the_parent_child_relation_is_a_birth_relation(self):
        # RootsMagic writes 0 for an ordinary biological child, and it
        # has to arrive as a birth relation rather than as "no
        # relationship" — a "no relationship" child is not a child in
        # Gramps' own birth-child bookkeeping.
        family = self.db.get_family_from_handle(self.db.get_family_handles()[0])
        references = family.get_child_ref_list()
        self.assertEqual(len(references), 1)
        self.assertEqual(references[0].get_father_relation(), ChildRefType.BIRTH)
        self.assertEqual(references[0].get_mother_relation(), ChildRefType.BIRTH)

    def test_an_alternate_name_lands_in_the_tree(self):
        # RootsMagic records a married name as an "unspecified" kind
        # that is not the primary name. Taking NameType 0 to mean
        # "primary" loses the name altogether.
        people = {
            self.db.get_person_from_handle(handle)
            .get_primary_name()
            .get_first_name(): self.db.get_person_from_handle(handle)
            for handle in self.db.get_person_handles()
        }
        mary = people["Mary"]
        self.assertEqual(mary.get_primary_name().get_surname(), "Jones")
        alternates = mary.get_alternate_names()
        self.assertEqual(len(alternates), 1)
        self.assertEqual(alternates[0].get_surname(), "Smith")
        self.assertEqual(alternates[0].get_type(), NameType.AKA)

    def test_the_citation_points_at_its_source(self):
        citation = self.db.get_citation_from_handle(self.db.get_citation_handles()[0])
        source = self.db.get_source_from_handle(citation.get_reference_handle())
        self.assertIsNotNone(source)
        self.assertEqual(source.get_title(), "Bristol Parish Register")

    def test_the_citation_is_referenced_by_the_person(self):
        people = [
            self.db.get_person_from_handle(h) for h in self.db.get_person_handles()
        ]
        john = next(
            p for p in people if p.get_primary_name().get_first_name() == "John"
        )
        self.assertTrue(john.get_citation_list())
        citation = self.db.get_citation_from_handle(john.get_citation_list()[0])
        self.assertIsNotNone(citation)

    def test_the_citation_carries_its_page(self):
        citation = self.db.get_citation_from_handle(self.db.get_citation_handles()[0])
        # The page is the one RootsMagic holds in the citation's own
        # detail fields.
        self.assertEqual(citation.get_page(), "p. 295")

    def test_the_citation_content_landed_in_the_tree(self):
        citation = self.db.get_citation_from_handle(self.db.get_citation_handles()[0])
        notes = [
            self.db.get_note_from_handle(handle) for handle in citation.get_note_list()
        ]
        self.assertTrue(notes)
        texts = [note.get() for note in notes]
        self.assertTrue(
            any("Citation name: Bristol 1851" in text for text in texts), texts
        )
        self.assertTrue(any("Page: p. 295" in text for text in texts), texts)
        self.assertTrue(any("Detail Ref#: folio 12" in text for text in texts), texts)
        # The researcher's own transcription comes across with its
        # RootsMagic markup still styled.
        transcription = next(note for note in notes if "entry text" in note.get())
        tags = transcription.get_styledtext().get_tags()
        self.assertEqual(len(tags), 1)
        self.assertEqual(tags[0].name, StyledTextTagType.BOLD)

    def test_every_citation_note_in_the_tree_is_one_line(self):
        # The citation's content sits in one note per RootsMagic
        # string, and each of those is a single line: a note that
        # sprawls over several labelled lines reads as a dump of the
        # import rather than as the researcher's citation.
        citation = self.db.get_citation_from_handle(self.db.get_citation_handles()[0])
        for handle in citation.get_note_list():
            note = self.db.get_note_from_handle(handle)
            if note.get_type() != "Citation":
                continue
            self.assertNotIn("\n", note.get(), note.get())

    def test_the_citation_detail_fields_are_one_line_of_name_value_pairs(self):
        citation = self.db.get_citation_from_handle(self.db.get_citation_handles()[0])
        notes = [
            self.db.get_note_from_handle(handle) for handle in citation.get_note_list()
        ]
        fields = next(note.get() for note in notes if note.get().startswith("Page:"))
        self.assertEqual(
            fields,
            "Page: p. 295; AccessDate: 12 Feb 2012; ItemOfInterest: the parish entry",
        )

    def test_the_source_fields_land_in_the_tree(self):
        # RootsMagic's source template asks for a set of fields, and
        # each one the researcher filled in comes across as an
        # attribute of the source.
        source = self.db.get_source_from_handle(self.db.get_source_handles()[0])
        attributes = {
            str(attr.get_type()): attr.get_value()
            for attr in source.get_attribute_list()
        }
        self.assertEqual(attributes.get("Author"), "Bristol Parish Office")
        self.assertEqual(attributes.get("Publication"), "Bristol : City Press, 1851")
        self.assertEqual(attributes.get("Note"), "a bold remark")

    def test_the_citation_fields_land_in_the_tree(self):
        citation = self.db.get_citation_from_handle(self.db.get_citation_handles()[0])
        attributes = {
            str(attr.get_type()): attr.get_value()
            for attr in citation.get_attribute_list()
        }
        self.assertEqual(attributes.get("Page"), "p. 295")
        self.assertEqual(attributes.get("AccessDate"), "12 Feb 2012")
        self.assertEqual(attributes.get("ItemOfInterest"), "the parish entry")

    def test_the_source_points_at_its_repository(self):
        source = self.db.get_source_from_handle(self.db.get_source_handles()[0])
        refs = source.get_reporef_list()
        self.assertEqual(len(refs), 1)
        repository = self.db.get_repository_from_handle(refs[0].get_reference_handle())
        self.assertIsNotNone(repository)
        self.assertEqual(repository.get_name(), "Bristol Archives")

    def test_the_event_points_at_a_real_place(self):
        events = [self.db.get_event_from_handle(h) for h in self.db.get_event_handles()]
        birth = next(e for e in events if e.get_type() == e.type.BIRTH)
        place = self.db.get_place_from_handle(birth.get_place_handle())
        self.assertIsNotNone(place)
        self.assertEqual(place.get_title(), "12 Bridge Street, Bristol")

    def test_the_place_detail_is_enclosed_by_its_place(self):
        places = [self.db.get_place_from_handle(h) for h in self.db.get_place_handles()]
        detail = next(p for p in places if p.get_title().startswith("12 Bridge"))
        refs = detail.get_placeref_list()
        self.assertEqual(len(refs), 1)
        parent = self.db.get_place_from_handle(refs[0].get_reference_handle())
        self.assertEqual(parent.get_title(), "Bristol, England")

    def test_the_repository_note_is_a_repository_note(self):
        # A RootsMagic address becomes a Gramps repository, so the note
        # on it is a repository note and not a place note.
        repository = self.db.get_repository_from_handle(
            self.db.get_repository_handles()[0]
        )
        notes = [self.db.get_note_from_handle(h) for h in repository.get_note_list()]
        self.assertEqual(len(notes), 1)
        self.assertEqual(notes[0].get_type().string, "Repository Note")
        self.assertFalse(notes[0].get_type().is_custom())

    def test_notes_came_across_with_their_styling(self):
        notes = [self.db.get_note_from_handle(h) for h in self.db.get_note_handles()]
        self.assertTrue(notes)
        styled = [n for n in notes if n.get_styledtext().get_tags()]
        self.assertTrue(styled)
        self.assertIn("John's own note", [n.get() for n in notes])

    def test_every_reference_resolves(self):
        """Nothing in the tree may point at something that is not there.

        A dangling handle is the failure that matters most in an
        import: the object looks fine in the tree view and breaks when
        it is opened. A note is the easy one to get wrong, because a
        note added without a handle is quietly given a new one.
        """
        db = self.db
        people = {h: db.get_person_from_handle(h) for h in db.get_person_handles()}
        families = {h: db.get_family_from_handle(h) for h in db.get_family_handles()}
        events = {h: db.get_event_from_handle(h) for h in db.get_event_handles()}
        places = {h: db.get_place_from_handle(h) for h in db.get_place_handles()}
        sources = {h: db.get_source_from_handle(h) for h in db.get_source_handles()}
        citations = {
            h: db.get_citation_from_handle(h) for h in db.get_citation_handles()
        }
        media = {h: db.get_media_from_handle(h) for h in db.get_media_handles()}
        repositories = {
            h: db.get_repository_from_handle(h) for h in db.get_repository_handles()
        }
        notes = {h for h in db.get_note_handles()}

        for person in people.values():
            for ref in person.get_event_ref_list():
                self.assertIn(ref.get_reference_handle(), events)
            for handle in person.get_family_handle_list():
                self.assertIn(handle, families)
            for handle in person.get_parent_family_handle_list():
                self.assertIn(handle, families)
            for handle in person.get_citation_list():
                self.assertIn(handle, citations)
            for handle in person.get_note_list():
                self.assertIn(handle, notes)

        for family in families.values():
            if family.get_father_handle():
                self.assertIn(family.get_father_handle(), people)
            if family.get_mother_handle():
                self.assertIn(family.get_mother_handle(), people)
            for ref in family.get_child_ref_list():
                self.assertIn(ref.get_reference_handle(), people)
            for ref in family.get_event_ref_list():
                self.assertIn(ref.get_reference_handle(), events)
            for handle in family.get_note_list():
                self.assertIn(handle, notes)

        for event in events.values():
            if event.get_place_handle():
                self.assertIn(event.get_place_handle(), places)
            for handle in event.get_citation_list():
                self.assertIn(handle, citations)
            for handle in event.get_note_list():
                self.assertIn(handle, notes)

        for place in places.values():
            for ref in place.get_placeref_list():
                self.assertIn(ref.get_reference_handle(), places)
            for handle in place.get_note_list():
                self.assertIn(handle, notes)

        for source in sources.values():
            for ref in source.get_reporef_list():
                self.assertIn(ref.get_reference_handle(), repositories)
            for handle in source.get_note_list():
                self.assertIn(handle, notes)

        for citation in citations.values():
            self.assertIn(citation.get_reference_handle(), sources)
            for handle in citation.get_note_list():
                self.assertIn(handle, notes)

        for item in media.values():
            for handle in item.get_note_list():
                self.assertIn(handle, notes)

        for repository in repositories.values():
            for handle in repository.get_note_list():
                self.assertIn(handle, notes)

    def test_a_persons_note_points_at_a_note_that_is_there(self):
        people = [
            self.db.get_person_from_handle(h) for h in self.db.get_person_handles()
        ]
        john = next(
            p for p in people if p.get_primary_name().get_first_name() == "John"
        )
        self.assertTrue(john.get_note_list())
        for handle in john.get_note_list():
            self.assertIsNotNone(self.db.get_note_from_handle(handle))

    def test_media_came_across(self):
        media = self.media_by_path("C:/photos/john.jpg")
        self.assertEqual(media.get_path(), "C:/photos/john.jpg")
        self.assertEqual(media.get_mime_type(), "image/jpeg")

    def test_an_event_with_no_date_lands_in_the_tree(self):
        # RootsMagic records plenty of events with no date at all, and
        # one of them used to stop the import dead.
        event = self.event_by_rmid("Event:7")
        self.assertIsNotNone(event)
        self.assertTrue(event.get_date_object().is_empty())

    def test_a_double_dated_year_lands_as_a_double_date(self):
        event = self.event_by_rmid("Event:8")
        self.assertIsNotNone(event)
        date = event.get_date_object()
        self.assertEqual(date.get_year(), 1675)
        self.assertTrue(date.get_slash())

    def test_a_quaker_date_lands_as_the_gregorian_date_it_falls_on(self):
        # RootsMagic writes "12da 11mo 1588", which is 12 January 1589.
        event = self.event_by_rmid("Event:9")
        self.assertIsNotNone(event)
        date = event.get_date_object()
        self.assertEqual(date.get_year(), 1589)
        self.assertEqual(date.get_month(), 1)
        self.assertEqual(date.get_day(), 12)

    def test_a_quarter_date_lands_without_a_month(self):
        event = self.event_by_rmid("Event:10")
        self.assertIsNotNone(event)
        date = event.get_date_object()
        self.assertEqual(date.get_year(), 2014)
        self.assertEqual(date.get_month(), 0)
        self.assertEqual(date.get_text(), "Q1 2014")

    def test_a_day_with_no_month_lands_in_the_tree(self):
        event = self.event_by_rmid("Event:11")
        self.assertIsNotNone(event)
        date = event.get_date_object()
        self.assertEqual(date.get_year(), 1921)
        self.assertEqual(date.get_day(), 13)

    def test_the_report_counts_what_gramps_cannot_hold(self):
        # The quarter of a quarter date and the qualifier on the
        # second end of a range are both things Gramps has no place
        # for, so they are counted rather than lost.
        self.assertEqual(
            self.info.notes["quarter dates (only the year came across)"], "1"
        )
        self.assertEqual(
            self.info.notes["dates whose second end has its own qualifier"], "1"
        )

    def test_a_media_item_with_no_date_lands_in_the_tree(self):
        media = self.media_by_path("C:/photos/house.jpg")
        self.assertIsNotNone(media)
        self.assertTrue(media.get_date_object().is_empty())

    def test_the_fields_still_carry_their_names_after_a_reopen(self):
        # A source attribute is stored with its type, so the field
        # name has to survive being written and read back from disk.
        self.db.close()
        reopened = make_tree(self.db_dir)
        try:
            source = reopened.get_source_from_handle(reopened.get_source_handles()[0])
            source_attributes = {
                str(attr.get_type()): attr.get_value()
                for attr in source.get_attribute_list()
            }
            self.assertEqual(source_attributes.get("Author"), "Bristol Parish Office")

            citation = reopened.get_citation_from_handle(
                reopened.get_citation_handles()[0]
            )
            citation_attributes = {
                str(attr.get_type()): attr.get_value()
                for attr in citation.get_attribute_list()
            }
            self.assertEqual(citation_attributes.get("Page"), "p. 295")
            self.assertEqual(
                citation_attributes.get("ItemOfInterest"), "the parish entry"
            )
        finally:
            reopened.close()
            self.db = make_tree(self.db_dir)

    def test_the_tree_still_opens(self):
        # The tree is re-read from disk, so this checks that what was
        # written is what a later Gramps session would see.
        self.db.close()
        reopened = make_tree(self.db_dir)
        try:
            self.assertEqual(reopened.get_number_of_people(), 4)
            self.assertEqual(reopened.get_number_of_families(), 1)
            self.assertEqual(reopened.get_number_of_citations(), 1)
        finally:
            reopened.close()
            self.db = make_tree(self.db_dir)

    def test_the_citation_still_carries_its_content_after_a_reopen(self):
        # A note is written after the citation that points at it, so
        # the citation's own note list has to survive being read back
        # from disk — otherwise the content is in the tree but the
        # citation does not point at it.
        self.db.close()
        reopened = make_tree(self.db_dir)
        try:
            citation = reopened.get_citation_from_handle(
                reopened.get_citation_handles()[0]
            )
            self.assertEqual(citation.get_page(), "p. 295")
            notes = [
                reopened.get_note_from_handle(handle)
                for handle in citation.get_note_list()
            ]
            self.assertTrue(notes)
            texts = [note.get() for note in notes]
            self.assertTrue(
                any("Citation name: Bristol 1851" in text for text in texts), texts
            )
            self.assertTrue(any("Page: p. 295" in text for text in texts), texts)
        finally:
            reopened.close()
            self.db = make_tree(self.db_dir)


class TestPlaceDetailParent(unittest.TestCase):
    """A place detail whose parent no event names.

    The only reference to the master place is the *detail's* site, so
    the parent has to come across with the detail — otherwise the
    detail arrives with no parent, and the parent place itself is
    missing from the tree.
    """

    def setUp(self):
        self._dir = tempfile.TemporaryDirectory(prefix="rm11_import_place_")
        self.rmtree_path = build_rmtree(
            Path(self._dir.name) / "fixture.rmtree", parent_only_via_site=True
        )
        self.db_dir = Path(self._dir.name) / "grampsdb"
        self.db = make_tree(self.db_dir)
        self.tree = read_tree(self.rmtree_path)
        self.info = Rm11Importer(self.db, self.tree, User()).run()

    def tearDown(self):
        self.db.close()
        self._dir.cleanup()

    def test_the_parent_place_lands_in_the_tree(self):
        places = [self.db.get_place_from_handle(h) for h in self.db.get_place_handles()]
        titles = {p.get_title() for p in places}
        self.assertIn("Bristol, England", titles)
        self.assertIn("12 Bridge Street, Bristol", titles)

    def test_the_detail_is_enclosed_by_its_parent(self):
        places = {
            h: self.db.get_place_from_handle(h) for h in self.db.get_place_handles()
        }
        detail = next(
            p for p in places.values() if p.get_title().startswith("12 Bridge")
        )
        refs = detail.get_placeref_list()
        self.assertEqual(len(refs), 1)
        parent = self.db.get_place_from_handle(refs[0].get_reference_handle())
        self.assertEqual(parent.get_title(), "Bristol, England")

    def test_the_parent_reference_resolves(self):
        places = {
            h: self.db.get_place_from_handle(h) for h in self.db.get_place_handles()
        }
        for place in places.values():
            for ref in place.get_placeref_list():
                self.assertIn(ref.get_reference_handle(), places)

    def test_no_place_is_reported_as_dropped(self):
        # The parent came across, so no place was lost.
        self.assertNotIn(
            "places that are referred to but not in the database", self.info.notes
        )


class TestDanglingPlaceReference(unittest.TestCase):
    """An event that points at a place the database does not hold."""

    def setUp(self):
        self._dir = tempfile.TemporaryDirectory(prefix="rm11_import_dangling_")
        self.rmtree_path = build_rmtree(
            Path(self._dir.name) / "fixture.rmtree", dangling_place=True
        )
        self.db_dir = Path(self._dir.name) / "grampsdb"
        self.db = make_tree(self.db_dir)
        self.tree = read_tree(self.rmtree_path)
        self.info = Rm11Importer(self.db, self.tree, User()).run()

    def tearDown(self):
        self.db.close()
        self._dir.cleanup()

    def test_the_import_still_finishes(self):
        self.assertEqual(self.db.get_number_of_people(), 4)

    def test_the_reference_is_counted(self):
        self.assertEqual(
            self.info.notes["places that are referred to but not in the database"], "1"
        )

    def test_the_event_points_at_no_place(self):
        # The place is not in the tree, so the event must not point at
        # something that is not there.
        events = [self.db.get_event_from_handle(h) for h in self.db.get_event_handles()]
        birth = next(e for e in events if e.get_type() == e.type.BIRTH)
        self.assertEqual(birth.get_place_handle(), "")


class TestRangeFromSortDate(unittest.TestCase):
    """A range whose only record is the SortDate.

    RootsMagic leaves the second date's bits empty when it records no
    second date, and empty bits read back as ten thousand years before
    the present. That is what would become the end of the range in
    Gramps.
    """

    def setUp(self):
        self._dir = tempfile.TemporaryDirectory(prefix="rm11_import_range_")
        self.rmtree_path = build_rmtree(
            Path(self._dir.name) / "fixture.rmtree", sort_date_range=True
        )
        self.db_dir = Path(self._dir.name) / "grampsdb"
        self.db = make_tree(self.db_dir)
        self.tree = read_tree(self.rmtree_path)
        Rm11Importer(self.db, self.tree, User()).run()

    def tearDown(self):
        self.db.close()
        self._dir.cleanup()

    def event(self):
        """The imported event that came from the SortDate."""
        for handle in self.db.get_event_handles():
            event = self.db.get_event_from_handle(handle)
            values = [attr.get_value() for attr in event.get_attribute_list()]
            if "Event:13" in values:
                return event
        return None

    def test_the_event_lands_in_the_tree(self):
        self.assertIsNotNone(self.event())

    def test_the_range_does_not_end_ten_thousand_years_ago(self):
        date = self.event().get_date_object()
        self.assertEqual(date.get_year(), 1920)
        self.assertEqual(date.get_stop_ymd(), (0, 0, 0))

    def test_the_range_is_still_a_range(self):
        date = self.event().get_date_object()
        self.assertEqual(date.get_modifier(), Date.MOD_RANGE)


class TestUnknownSortDateModifier(unittest.TestCase):
    """A date whose modifier this importer does not know.

    Gramps has no equivalent for a modifier the importer cannot read,
    so the modifier is dropped. The date says so in its text, and the
    import report counts the dates it happened to.
    """

    def setUp(self):
        self._dir = tempfile.TemporaryDirectory(prefix="rm11_import_modifier_")
        self.rmtree_path = build_rmtree(
            Path(self._dir.name) / "fixture.rmtree", unknown_modifier=True
        )
        self.db_dir = Path(self._dir.name) / "grampsdb"
        self.db = make_tree(self.db_dir)
        self.tree = read_tree(self.rmtree_path)
        self.info = Rm11Importer(self.db, self.tree, User()).run()

    def tearDown(self):
        self.db.close()
        self._dir.cleanup()

    def event(self):
        """The imported event whose modifier the importer could not read."""
        for handle in self.db.get_event_handles():
            event = self.db.get_event_from_handle(handle)
            values = [attr.get_value() for attr in event.get_attribute_list()]
            if "Event:14" in values:
                return event
        return None

    def media(self):
        """The imported photograph whose modifier could not be read."""
        for handle in self.db.get_media_handles():
            media = self.db.get_media_from_handle(handle)
            if media.get_path() == "C:/photos/church.jpg":
                return media
        return None

    def test_the_report_counts_the_event(self):
        self.assertEqual(
            self.info.notes[
                "dates with a modifier in a form this importer does not recognise"
            ],
            "1",
        )

    def test_the_report_counts_the_media(self):
        self.assertEqual(
            self.info.notes[
                "media dates with a modifier in a form this importer does not recognise"
            ],
            "1",
        )

    def test_the_date_keeps_its_year(self):
        self.assertIsNotNone(self.event())
        self.assertEqual(self.event().get_date_object().get_year(), 1900)

    def test_the_date_says_so_in_its_text(self):
        self.assertIn("unknown modifier", self.event().get_date_object().get_text())

    def test_the_media_date_says_so_in_its_text(self):
        self.assertIsNotNone(self.media())
        self.assertIn("unknown modifier", self.media().get_date_object().get_text())


class TestUnknownDateCodeModifier(unittest.TestCase):
    """A date code whose directional letter this importer does not know.

    RootsMagic's own vocabulary for the letter is closed, so this is
    the shape of a code from a RootsMagic the importer has not caught
    up with. Gramps has no modifier the importer cannot read, so the
    modifier is dropped: the date says so in its text, and the import
    report counts the dates it happened to.
    """

    def setUp(self):
        self._dir = tempfile.TemporaryDirectory(prefix="rm11_import_datecode_")
        self.rmtree_path = build_rmtree(
            Path(self._dir.name) / "fixture.rmtree", unknown_date_code=True
        )
        self.db_dir = Path(self._dir.name) / "grampsdb"
        self.db = make_tree(self.db_dir)
        self.tree = read_tree(self.rmtree_path)
        self.info = Rm11Importer(self.db, self.tree, User()).run()

    def tearDown(self):
        self.db.close()
        self._dir.cleanup()

    def event(self):
        """The imported event whose modifier could not be read."""
        for handle in self.db.get_event_handles():
            event = self.db.get_event_from_handle(handle)
            values = [attr.get_value() for attr in event.get_attribute_list()]
            if "Event:15" in values:
                return event
        return None

    def media(self):
        """The imported photograph whose modifier could not be read."""
        for handle in self.db.get_media_handles():
            media = self.db.get_media_from_handle(handle)
            if media.get_path() == "C:/photos/school.jpg":
                return media
        return None

    def test_the_report_counts_the_event(self):
        self.assertEqual(
            self.info.notes[
                "dates with a modifier in a form this importer does not recognise"
            ],
            "1",
        )

    def test_the_report_counts_the_media(self):
        self.assertEqual(
            self.info.notes[
                "media dates with a modifier in a form this importer does not recognise"
            ],
            "1",
        )

    def test_the_date_keeps_its_year(self):
        self.assertIsNotNone(self.event())
        self.assertEqual(self.event().get_date_object().get_year(), 1900)

    def test_the_date_says_so_in_its_text(self):
        self.assertIn("unknown modifier", self.event().get_date_object().get_text())

    def test_the_media_date_says_so_in_its_text(self):
        self.assertIsNotNone(self.media())
        self.assertIn("unknown modifier", self.media().get_date_object().get_text())


class TestNoteLinks(unittest.TestCase):
    """A note with two links to two addresses.

    A Gramps tag carries one value over every range it holds, so two
    links to two addresses need a tag each. One tag for both would send
    the first link to the second one's address.
    """

    def setUp(self):
        self._dir = tempfile.TemporaryDirectory(prefix="rm11_import_links_")
        self.rmtree_path = build_rmtree(
            Path(self._dir.name) / "fixture.rmtree", two_links=True
        )
        self.db_dir = Path(self._dir.name) / "grampsdb"
        self.db = make_tree(self.db_dir)
        self.tree = read_tree(self.rmtree_path)
        Rm11Importer(self.db, self.tree, User()).run()

    def tearDown(self):
        self.db.close()
        self._dir.cleanup()

    def linked_note(self, db):
        """The note with the two links in it."""
        notes = [db.get_note_from_handle(h) for h in db.get_note_handles()]
        return next(
            n
            for n in notes
            if any(
                tag.name == StyledTextTagType.LINK
                for tag in n.get_styledtext().get_tags()
            )
        )

    def test_each_link_keeps_its_own_address(self):
        tags = self.linked_note(self.db).get_styledtext().get_tags()
        self.assertEqual(len(tags), 2)
        self.assertEqual(
            [tag.value for tag in tags],
            ["http://one.example/x", "http://two.example/y"],
        )

    def test_gramps_sees_both_addresses(self):
        urls = [
            value
            for domain, kind, prop, value in self.linked_note(self.db).get_links()
            if domain == "external"
        ]
        self.assertEqual(sorted(urls), ["http://one.example/x", "http://two.example/y"])

    def test_the_addresses_survive_a_reopen(self):
        # The note is written to disk, so the tags have to come back
        # with their own addresses rather than with the last one.
        self.db.close()
        reopened = make_tree(self.db_dir)
        try:
            tags = self.linked_note(reopened).get_styledtext().get_tags()
            self.assertEqual(
                sorted(tag.value for tag in tags),
                ["http://one.example/x", "http://two.example/y"],
            )
        finally:
            reopened.close()
            self.db = make_tree(self.db_dir)


class TestImportErrorsAreNotMasked(unittest.TestCase):
    """An error during the import has to reach the caller as itself.

    The progress meter is a nicety, and a user whose ``progress()`` is
    the wrong shape is tolerated. But an error raised by the import
    itself must not be swallowed on the way out: a caller that sees
    "generator didn't stop after throw()" learns nothing at all.
    """

    def setUp(self):
        self._dir = tempfile.TemporaryDirectory(prefix="rm11_import_error_")
        self.rmtree_path = build_rmtree(Path(self._dir.name) / "fixture.rmtree")
        self.db_dir = Path(self._dir.name) / "grampsdb"
        self.db = make_tree(self.db_dir)
        self.tree = read_tree(self.rmtree_path)

    def tearDown(self):
        self.db.close()
        self._dir.cleanup()

    def import_with(self, error, user=None):
        """Run the import with a builder that raises ``error``."""
        original = rmimport.importer.build_person

        def boom(record, ctx):
            raise error

        rmimport.importer.build_person = boom
        try:
            Rm11Importer(self.db, self.tree, user or User()).run()
        finally:
            rmimport.importer.build_person = original

    def test_a_type_error_reaches_the_caller(self):
        with self.assertRaises(TypeError) as caught:
            self.import_with(TypeError("the builder fell over"))
        self.assertIn("the builder fell over", str(caught.exception))

    def test_an_attribute_error_reaches_the_caller(self):
        with self.assertRaises(AttributeError) as caught:
            self.import_with(AttributeError("the builder fell over"))
        self.assertIn("the builder fell over", str(caught.exception))

    def test_the_error_is_not_turned_into_a_generator_error(self):
        with self.assertRaises(Exception) as caught:
            self.import_with(TypeError("the builder fell over"))
        self.assertNotIn("generator didn't stop", str(caught.exception))

    def test_a_failed_import_leaves_the_tree_as_it_was(self):
        with self.assertRaises(TypeError):
            self.import_with(TypeError("the builder fell over"))
        self.assertEqual(self.db.get_number_of_people(), 0)

    def test_a_user_whose_progress_is_not_a_context_manager_still_gets_an_import(self):
        class OddUser:
            """A user whose progress() is not a context manager."""

            def progress(self, *args, **kwargs):
                return "not a context manager"

        Rm11Importer(self.db, self.tree, OddUser()).run()
        self.assertEqual(self.db.get_number_of_people(), 4)

    def test_a_user_whose_progress_takes_other_arguments_still_gets_an_import(self):
        class OtherUser:
            """A user whose progress() takes no arguments at all."""

            def progress(self):
                raise AssertionError("the meter should not have been called")

        Rm11Importer(self.db, self.tree, OtherUser()).run()
        self.assertEqual(self.db.get_number_of_people(), 4)


class TestCitationsGrampsCannotHold(unittest.TestCase):
    """The citation attachments Gramps cannot hold are counted.

    RootsMagic attaches a citation to a source, and to another
    citation. Gramps can do neither, so those attachments are lost —
    and the import report says how many were lost, rather than the
    loss passing in silence.
    """

    def setUp(self):
        self._dir = tempfile.TemporaryDirectory(prefix="rm11_import_citations_")
        self.rmtree_path = build_rmtree(
            Path(self._dir.name) / "fixture.rmtree",
            citation_on_source=True,
            citation_on_citation=True,
        )
        self.db_dir = Path(self._dir.name) / "grampsdb"
        self.db = make_tree(self.db_dir)
        self.tree = read_tree(self.rmtree_path)
        self.info = Rm11Importer(self.db, self.tree, User()).run()

    def tearDown(self):
        self.db.close()
        self._dir.cleanup()

    def test_the_report_counts_the_attachments_gramps_cannot_hold(self):
        self.assertEqual(
            self.info.notes[
                "citations attached to a source (Gramps sources cannot own citations)"
            ],
            "1",
        )
        self.assertEqual(
            self.info.notes[
                "citations attached to another citation "
                "(Gramps citations cannot own citations)"
            ],
            "1",
        )

    def test_the_citations_come_across(self):
        # The attachment is lost; the citation is the researcher's work
        # and comes across.
        self.assertEqual(self.db.get_number_of_citations(), 3)

    def test_the_source_carries_no_citation(self):
        # Gramps has no place for the attachment, so the source owns no
        # citation. That is why the count is in the report.
        source = self.db.get_source_from_handle(self.db.get_source_handles()[0])
        self.assertEqual(source.get_citation_list(), [])


class TestCitationsRenderedFromTheSourceTemplate(unittest.TestCase):
    """The citation text of a citation whose fields are on the source.

    RootsMagic renders such a citation from the master's fields and
    does not store the rendering on the citation row, so the importer
    works it out from the source template. The result has to reach
    the tree as a note on the citation, with RootsMagic's styling
    still on it.
    """

    def setUp(self):
        self._dir = tempfile.TemporaryDirectory(prefix="rm11_import_rendered_")
        self.rmtree_path = build_rmtree(
            Path(self._dir.name) / "fixture.rmtree",
            citation_without_fields=True,
        )
        self.db_dir = Path(self._dir.name) / "grampsdb"
        self.db = make_tree(self.db_dir)
        self.tree = read_tree(self.rmtree_path)
        self.info = Rm11Importer(self.db, self.tree, User()).run()

    def tearDown(self):
        self.db.close()
        self._dir.cleanup()

    def citation_by_rmid(self, rmid):
        """The imported citation carrying a RootsMagic id."""
        for handle in self.db.get_citation_handles():
            citation = self.db.get_citation_from_handle(handle)
            values = [attr.get_value() for attr in citation.get_attribute_list()]
            if rmid in values:
                return citation
        return None

    def notes_of(self, obj):
        """The notes hanging off an object, as their text."""
        return [
            self.db.get_note_from_handle(handle).get() for handle in obj.get_note_list()
        ]

    def test_the_rendered_citation_text_is_on_the_citation(self):
        citation = self.citation_by_rmid("Citation:4")
        self.assertIsNotNone(citation)
        self.assertIn(
            "Footnote: Bristol Parish Office, Bristol : City Press, 1851",
            self.notes_of(citation),
        )

    def test_the_rendered_citation_keeps_rootsmagics_styling(self):
        citation = self.citation_by_rmid("Citation:4")
        note = next(
            self.db.get_note_from_handle(handle)
            for handle in citation.get_note_list()
            if self.db.get_note_from_handle(handle).get().startswith("Footnote:")
        )
        tags = note.get_styledtext().get_tags()
        self.assertEqual(len(tags), 1)
        self.assertEqual(tags[0].name, StyledTextTagType.ITALIC)

    def test_the_short_footnote_is_rendered_too(self):
        citation = self.citation_by_rmid("Citation:4")
        self.assertIn(
            "Short footnote: Bristol Parish Office, Bristol : City Press, 1851",
            self.notes_of(citation),
        )

    def test_the_bibliography_is_on_the_source(self):
        source = self.db.get_source_from_handle(self.db.get_source_handles()[0])
        self.assertIn(
            "Bibliography: Bristol Parish Office. Bristol : City Press, 1851.",
            self.notes_of(source),
        )

    def test_no_citation_is_reported_as_having_no_text(self):
        # Every citation in this tree has a template to render it
        # with, so none of them is reported as having no text.
        self.assertNotIn(
            "citations with no rendered text (no source template to render them)",
            self.info.notes,
        )


class TestCitationsWithNothingToRenderThem(unittest.TestCase):
    """A citation whose source has no template to render it with.

    Nothing can be worked out for such a citation, so it is counted in
    the import report rather than quietly arriving with no text.
    """

    def setUp(self):
        self._dir = tempfile.TemporaryDirectory(prefix="rm11_import_notemplate_")
        self.rmtree_path = build_rmtree(
            Path(self._dir.name) / "fixture.rmtree",
            no_source_template=True,
        )
        self.db_dir = Path(self._dir.name) / "grampsdb"
        self.db = make_tree(self.db_dir)
        self.tree = read_tree(self.rmtree_path)
        self.info = Rm11Importer(self.db, self.tree, User()).run()

    def tearDown(self):
        self.db.close()
        self._dir.cleanup()

    def test_the_citation_is_counted_as_having_no_rendered_text(self):
        self.assertEqual(
            self.info.notes[
                "citations with no rendered text (no source template to render them)"
            ],
            "1",
        )

    def test_the_citation_still_comes_across(self):
        # The citation is the researcher's work, and it comes across
        # even where its text cannot be rendered.
        self.assertEqual(self.db.get_number_of_citations(), 1)


class TestReportLabels(unittest.TestCase):
    """The wording of the import report.

    Every count is named in one table, so that the whole report is
    written the same way and can be translated as a whole. No two
    counts share a wording, so one can never quietly overwrite
    another.
    """

    def setUp(self):
        self._dir = tempfile.TemporaryDirectory(prefix="rm11_import_report_")
        self.rmtree_path = build_rmtree(Path(self._dir.name) / "fixture.rmtree")
        self.db_dir = Path(self._dir.name) / "grampsdb"
        self.db = make_tree(self.db_dir)
        self.tree = read_tree(self.rmtree_path)
        self.info = Rm11Importer(self.db, self.tree, User()).run()

    def tearDown(self):
        self.db.close()
        self._dir.cleanup()

    def test_every_label_in_the_report_comes_from_the_one_table(self):
        # A label written anywhere else would not be translatable, and
        # the report would be half in one language and half in another.
        labels = set(report_labels().values())
        self.assertTrue(set(self.info.notes).issubset(labels))

    def test_no_two_counts_share_a_wording(self):
        labels = list(report_labels().values())
        self.assertEqual(len(labels), len(set(labels)))

    def test_the_media_with_no_path_is_counted_once(self):
        # The reader counted the media with no path as well as the
        # builder did, and the two counts shared a wording, so one
        # quietly overwrote the other. The builder owns it now.
        self.assertNotIn("media_without_path", self.tree.dropped)
        self.assertEqual(self.info.notes["media with no file path"], "1")

    def test_every_count_the_reader_keeps_has_a_wording(self):
        for key in self.tree.dropped:
            self.assertIn(key, report_labels())


class TestReferencesToObjectsThatAreNotImported(unittest.TestCase):
    """A reference to an object that never lands must not dangle.

    A media item with no file, and a citation whose source is not in
    the tree, are not imported. The objects that point at them must
    point at nothing, rather than at a handle that is not in the tree.
    """

    def setUp(self):
        self._dir = tempfile.TemporaryDirectory(prefix="rm11_import_dangling_")
        self.rmtree_path = build_rmtree(Path(self._dir.name) / "fixture.rmtree")
        self.db_dir = Path(self._dir.name) / "grampsdb"
        self.db = make_tree(self.db_dir)
        self.tree = read_tree(self.rmtree_path)
        self.info = Rm11Importer(self.db, self.tree, User()).run()

    def tearDown(self):
        self.db.close()
        self._dir.cleanup()

    def test_the_person_points_at_no_media_without_a_file(self):
        john = next(
            p
            for p in (
                self.db.get_person_from_handle(h) for h in self.db.get_person_handles()
            )
            if p.get_primary_name().get_first_name() == "John"
        )
        media = {
            h: self.db.get_media_from_handle(h) for h in self.db.get_media_handles()
        }
        for ref in john.get_media_list():
            self.assertIn(ref.get_reference_handle(), media)

    def test_the_media_with_no_file_does_not_come_across(self):
        # Two of the three media rows have a file; the third does not.
        self.assertEqual(self.db.get_number_of_media(), 2)


class TestParentChildRelations(unittest.TestCase):
    """Every RootsMagic relationship code lands in a real Gramps tree."""

    #: The Gramps relation each RootsMagic code is expected to become.
    EXPECTED = {
        REL_BIRTH: ChildRefType.BIRTH,
        REL_ADOPTED: ChildRefType.ADOPTED,
        REL_STEP: ChildRefType.STEPCHILD,
        REL_FOSTER: ChildRefType.FOSTER,
        REL_UNKNOWN: ChildRefType.UNKNOWN,
    }

    #: The RootsMagic codes Gramps has no built-in for, and the wording
    #: each one is expected to keep.
    EXPECTED_CUSTOM = {
        REL_RELATED: "Related",
        REL_GUARDIAN: "Guardian",
        REL_SEALED: "Sealed",
    }

    def setUp(self):
        self._dir = tempfile.TemporaryDirectory(prefix="rm11_import_rel_")
        self.rmtree_path = build_relation_tree(
            Path(self._dir.name) / "relations.rmtree"
        )
        self.db_dir = Path(self._dir.name) / "grampsdb"
        self.db = make_tree(self.db_dir)
        self.info = Rm11Importer(self.db, read_tree(self.rmtree_path), User()).run()

    def tearDown(self):
        self.db.close()
        self._dir.cleanup()

    # -- helpers ---------------------------------------------------------

    def person_handle(self, first_name):
        """The handle of the imported person with a given first name."""
        for handle in self.db.get_person_handles():
            person = self.db.get_person_from_handle(handle)
            if person.get_primary_name().get_first_name() == first_name:
                return handle
        raise AssertionError(f"no imported person called {first_name!r}")

    def child_ref(self, father_code):
        """The family's child reference for the child of that relation."""
        family = self.db.get_family_from_handle(self.db.get_family_handles()[0])
        handle = self.person_handle(f"Child{father_code}")
        refs = [
            ref
            for ref in family.get_child_ref_list()
            if ref.get_reference_handle() == handle
        ]
        self.assertEqual(len(refs), 1)
        return refs[0]

    def assert_relation(self, relation, code):
        """The Gramps relation expected for a RootsMagic code."""
        if code in self.EXPECTED:
            self.assertEqual(relation, self.EXPECTED[code], relation)
        else:
            self.assertTrue(relation.is_custom(), relation)
            self.assertEqual(relation.string, self.EXPECTED_CUSTOM[code], relation)

    # -- the tests -------------------------------------------------------

    def test_every_relation_code_lands_in_the_tree(self):
        for code in sorted(RELATION_NAMES):
            with self.subTest(code=code):
                reference = self.child_ref(code)
                self.assert_relation(reference.get_father_relation(), code)
                self.assert_relation(
                    reference.get_mother_relation(), RELATION_PAIRS[code]
                )

    def test_a_birth_child_arrives_as_a_birth_child(self):
        # The one that matters most: RootsMagic writes 0 for an
        # ordinary biological child, and it has to arrive as a birth
        # relation and not as "no relationship".
        reference = self.child_ref(REL_BIRTH)
        self.assertEqual(reference.get_father_relation(), ChildRefType.BIRTH)
        self.assertEqual(reference.get_mother_relation(), ChildRefType.BIRTH)

    def test_an_adopted_child_is_not_a_birth_child(self):
        reference = self.child_ref(REL_ADOPTED)
        self.assertEqual(reference.get_father_relation(), ChildRefType.ADOPTED)

    def test_the_child_points_back_at_the_family(self):
        for code in sorted(RELATION_NAMES):
            with self.subTest(code=code):
                person = self.db.get_person_from_handle(
                    self.person_handle(f"Child{code}")
                )
                self.assertEqual(
                    person.get_parent_family_handle_list(),
                    list(self.db.get_family_handles()),
                )

    def test_the_relations_survive_a_reopen(self):
        # The tree is re-read from disk, so this checks that what was
        # written is what a later Gramps session would see.
        self.db.close()
        self.db = make_tree(self.db_dir)
        try:
            for code in sorted(RELATION_NAMES):
                with self.subTest(code=code):
                    reference = self.child_ref(code)
                    self.assert_relation(reference.get_father_relation(), code)
        finally:
            self.db.close()
            self.db = make_tree(self.db_dir)


class TestImportTwice(ImportTestCase):
    """Importing the same tree twice must not collide."""

    def test_two_imports_both_land(self):
        Rm11Importer(self.db, read_tree(self.rmtree_path), User()).run()
        Rm11Importer(self.db, read_tree(self.rmtree_path), User()).run()
        self.assertEqual(self.db.get_number_of_people(), 8)
        self.assertEqual(self.db.get_number_of_families(), 2)


class TestPluginEntryPoint(ImportTestCase):
    """The function Gramps calls."""

    def test_import_data(self):
        info = Rm11Import.importData(self.db, str(self.rmtree_path), User())
        self.assertIsNotNone(info)
        self.assertEqual(self.db.get_number_of_people(), 4)

    def test_a_file_that_is_not_a_rootsmagic_tree_is_refused(self):
        path = Path(self._dir.name) / "not.rmtree"
        path.write_text("nonsense")
        self.assertIsNone(Rm11Import.importData(self.db, str(path), User()))
        self.assertEqual(self.db.get_number_of_people(), 0)

    def test_a_missing_file_is_refused(self):
        missing = Path(self._dir.name) / "missing.rmtree"
        self.assertIsNone(Rm11Import.importData(self.db, str(missing), User()))
        self.assertEqual(self.db.get_number_of_people(), 0)


if __name__ == "__main__":
    unittest.main()
