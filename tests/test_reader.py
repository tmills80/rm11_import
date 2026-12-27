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

"""Reading a RootsMagic database."""

from __future__ import annotations

import sqlite3
import tempfile
import unittest
from pathlib import Path

from rmimport.reader import (
    OWNER_CITATION,
    OWNER_EVENT,
    OWNER_PERSON,
    OWNER_REPOSITORY,
    OWNER_SOURCE,
    read_tree,
)
from rmimport.records import REL_BIRTH

from .fixture import RELATION_NAMES, build_relation_tree, build_rmtree


class TestReadTree(unittest.TestCase):
    """The synthetic RootsMagic tree, read back."""

    @classmethod
    def setUpClass(cls):
        cls._dir = tempfile.TemporaryDirectory(prefix="rm11_import_test_")
        cls.path = build_rmtree(Path(cls._dir.name) / "fixture.rmtree")
        cls.tree = read_tree(cls.path)

    @classmethod
    def tearDownClass(cls):
        cls._dir.cleanup()

    def test_version(self):
        self.assertEqual(self.tree.rm_version, 11000)

    def test_people(self):
        self.assertEqual(len(self.tree.people), 4)
        john = next(p for p in self.tree.people if p.person_id == 1)
        self.assertEqual(john.unique_id, "RM-UUID-1")
        # RootsMagic: 0 = male, 1 = female, 2 = unknown.
        self.assertEqual(john.sex, 0)
        self.assertFalse(john.is_private)
        self.assertEqual(john.primary_name.surname, "Smith")
        self.assertEqual(john.primary_name.given, "John")
        self.assertEqual(john.primary_name.suffix, "Sr.")
        self.assertEqual(john.primary_name.nickname, "Johnny")

    def test_alternate_names(self):
        mary = next(p for p in self.tree.people if p.person_id == 2)
        self.assertEqual(len(mary.alt_names), 1)
        # RootsMagic records a married name as an "unspecified" kind
        # that is not the primary one, so the name's kind says nothing
        # about which row is the primary.
        self.assertEqual(mary.alt_names[0].name_type, 0)
        self.assertEqual(mary.alt_names[0].surname, "Smith")

    def test_a_second_unspecified_name_is_kept_as_an_alternate(self):
        # A person with two NameType=0 rows has a primary name and an
        # alternate one. Taking NameType 0 to mean "primary" loses the
        # second one.
        mary = next(p for p in self.tree.people if p.person_id == 2)
        self.assertEqual(mary.primary_name.surname, "Jones")
        self.assertEqual([n.surname for n in mary.alt_names], ["Smith"])

    def test_the_primary_name_is_the_one_rootsmagic_flags(self):
        # IsPrimary says which row is the primary; NameType does not.
        john = next(p for p in self.tree.people if p.person_id == 1)
        self.assertTrue(john.primary_name.is_primary)
        anne = next(p for p in self.tree.people if p.person_id == 3)
        self.assertTrue(anne.primary_name.is_primary)
        self.assertFalse(anne.alt_names[0].is_primary)

    def test_person_events(self):
        john = next(p for p in self.tree.people if p.person_id == 1)
        self.assertEqual(john.event_ids, (1, 2, 3))

    def test_person_is_a_parent_and_a_child(self):
        anne = next(p for p in self.tree.people if p.person_id == 3)
        # Anne is a child in family 1, and a parent in no family.
        self.assertEqual(anne.parent_family_ids, (1,))
        self.assertEqual(anne.child_family_ids, ())
        john = next(p for p in self.tree.people if p.person_id == 1)
        self.assertEqual(john.child_family_ids, (1,))

    def test_private_and_living_flags(self):
        pat = next(p for p in self.tree.people if p.person_id == 4)
        self.assertTrue(pat.is_private)
        anne = next(p for p in self.tree.people if p.person_id == 3)
        self.assertTrue(anne.living)

    def test_families_and_children(self):
        self.assertEqual(len(self.tree.families), 1)
        family = self.tree.families[0]
        self.assertEqual(family.father_id, 1)
        self.assertEqual(family.mother_id, 2)
        self.assertEqual(len(family.children), 1)
        self.assertEqual(family.children[0].child_id, 3)
        # RootsMagic's relationship codes, carried through as they are.
        # 0 is Birth — the value it writes for an ordinary biological
        # child — so the code must not be read as a yes/no.
        self.assertEqual(family.children[0].rel_father, REL_BIRTH)
        self.assertEqual(family.children[0].rel_mother, REL_BIRTH)

    def test_events(self):
        self.assertEqual(len(self.tree.events), 12)
        birth = next(e for e in self.tree.events if e.event_id == 1)
        self.assertEqual(birth.event_type_name, "Birth")
        self.assertEqual(birth.date.year, 1900)
        self.assertEqual(birth.date.month, 1)
        self.assertEqual(birth.date.day, 1)
        self.assertEqual(birth.date.text, "1 Jan 1900")
        self.assertEqual(birth.description, "Born at home")
        self.assertTrue(birth.is_primary)
        # OwnerType 0 is a person.
        self.assertEqual(birth.owner_type, 0)
        self.assertEqual(birth.owner_id, 1)

    def test_family_event(self):
        marriage = next(e for e in self.tree.events if e.event_id == 4)
        # OwnerType 1 is a family.
        self.assertEqual(marriage.owner_type, 1)
        self.assertEqual(marriage.owner_id, 1)
        self.assertEqual(marriage.event_type_name, "Marriage")

    def test_custom_fact_type_keeps_its_name(self):
        custom = next(e for e in self.tree.events if e.event_id == 5)
        self.assertEqual(custom.event_type_name, "Emigrated")

    def test_places_are_deduplicated_against_their_master(self):
        # Place 2 is a duplicate of the master place 1, so only the
        # master is imported — and the event points at the master.
        self.assertEqual(len(self.tree.places), 2)
        place_ids = {p.place_id for p in self.tree.places}
        self.assertEqual(place_ids, {1, 3})

        birth = next(e for e in self.tree.events if e.event_id == 1)
        self.assertEqual(birth.place_id, 1)
        self.assertEqual(birth.site_id, 3)

    def test_place_detail_knows_its_parent(self):
        detail = next(p for p in self.tree.places if p.place_id == 3)
        self.assertEqual(detail.parent_place_id, 1)
        self.assertEqual(detail.place_type, 2)

    def test_coordinates_are_converted_to_degrees(self):
        master = next(p for p in self.tree.places if p.place_id == 1)
        self.assertAlmostEqual(master.latitude, 5.1507, places=4)
        self.assertAlmostEqual(master.longitude, -0.0272, places=4)

    def test_sources(self):
        self.assertEqual(len(self.tree.sources), 1)
        source = self.tree.sources[0]
        self.assertEqual(source.name, "Bristol Parish Register")
        self.assertEqual(source.ref_number, "BPR/1/2")
        self.assertEqual(source.actual_text, "The transcribed entry")
        self.assertEqual(source.comments, "Some comments")

    def test_a_source_reads_its_detail_fields(self):
        # RootsMagic keeps the master source's own fields in a BLOB on
        # the source row, in the same shape a citation's detail fields
        # come in.
        source = self.tree.sources[0]
        self.assertEqual(
            [(detail.name, detail.value) for detail in source.details],
            [
                ("Author", "Bristol Parish Office"),
                ("Publication", "Bristol : City Press, 1851"),
                ("Note", "a <b>bold</b> remark"),
            ],
        )

    def test_citations(self):
        self.assertEqual(len(self.tree.citations), 1)
        citation = self.tree.citations[0]
        self.assertEqual(citation.source_id, 1)
        self.assertEqual(citation.ref_number, "folio 12")
        self.assertEqual(citation.actual_text, "The <b>entry</b> text")
        self.assertEqual(citation.citation_name, "Bristol 1851")

    def test_a_citation_reads_its_detail_fields(self):
        # RootsMagic keeps a citation's details in a BLOB on the
        # citation row, as XML.
        citation = self.tree.citations[0]
        self.assertEqual(
            [(detail.name, detail.value) for detail in citation.details],
            [
                ("Page", "p. 295"),
                ("AccessDate", "12 Feb 2012"),
                ("ItemOfInterest", "the <b>parish</b> entry"),
            ],
        )

    def test_the_page_comes_from_the_citation_detail_fields(self):
        # RootsMagic keeps the page in the detail fields. RefNumber is
        # the citation's own reference number, which is a different
        # thing.
        self.assertEqual(self.tree.citations[0].page, "p. 295")

    def test_each_rootsmagic_string_becomes_a_note_of_its_own(self):
        # Everything the citation holds that Gramps has no field for
        # goes into a note on the citation — one RootsMagic string per
        # note, so that each note is one line the researcher can read.
        texts = [
            note.text
            for note in self.tree.notes
            if (OWNER_CITATION, 1) in note.owners and note.note_type == "Citation"
        ]
        self.assertIn("Citation name: Bristol 1851", texts)
        self.assertIn("Short footnote: fn", texts)
        self.assertIn("Detail Ref#: folio 12", texts)
        # The detail fields are a list of name/value rows, and they go
        # out as one row per field on a single line.
        self.assertIn(
            "Page: p. 295; AccessDate: 12 Feb 2012; "
            "ItemOfInterest: the <b>parish</b> entry",
            texts,
        )

    def test_every_citation_note_is_one_line(self):
        # A note that sprawls over several labelled lines reads as a
        # dump of the import rather than as the researcher's citation.
        for note in self.tree.notes:
            if (OWNER_CITATION, 1) in note.owners and note.note_type == "Citation":
                self.assertNotIn("\n", note.text)

    def test_the_rendered_citation_comes_first(self):
        # The note that carries RootsMagic's styling is the one a
        # researcher meets first — and the order the researcher's own
        # Gramps tree holds the citation's notes in.
        texts = [
            note.text
            for note in self.tree.notes
            if (OWNER_CITATION, 1) in note.owners and note.note_type == "Citation"
        ]
        self.assertEqual(
            texts[0],
            "Footnote: Bristol Parish Office, <i>Bristol : City Press, 1851</i> p. 295",
        )

    def test_the_footnote_is_rendered_from_the_source_template(self):
        # RootsMagic stored no footnote for this citation, so the
        # rendering is worked out from the source template and the
        # fields the citation holds: the master's fields and the
        # citation's own.
        texts = [
            note.text
            for note in self.tree.notes
            if (OWNER_CITATION, 1) in note.owners and note.note_type == "Citation"
        ]
        self.assertIn(
            "Footnote: Bristol Parish Office, <i>Bristol : City Press, 1851</i> p. 295",
            texts,
        )

    def test_the_stored_short_footnote_is_kept(self):
        # Where RootsMagic stored its own rendering, that is the
        # wording the researcher sees, and it is kept as it is.
        texts = [
            note.text
            for note in self.tree.notes
            if (OWNER_CITATION, 1) in note.owners and note.note_type == "Citation"
        ]
        self.assertIn("Short footnote: fn", texts)

    def test_the_bibliography_is_rendered_onto_the_source(self):
        # The bibliography is the source's own entry in a report's list
        # of sources, so it hangs off the source rather than off any
        # one citation of it.
        texts = [
            note.text
            for note in self.tree.notes
            if (OWNER_SOURCE, 1) in note.owners and note.note_type == "Source Note"
        ]
        self.assertIn(
            "Bibliography: Bristol Parish Office. <i>Bristol : City Press, 1851</i>.",
            texts,
        )

    def test_no_citation_is_left_without_a_rendered_text(self):
        # Every citation in this tree has a template to render it
        # with, so none of them is reported as having no text.
        self.assertNotIn("citations_without_rendered_text", self.tree.dropped)

    def test_citation_links_reach_the_event_and_the_person(self):
        birth = next(e for e in self.tree.events if e.event_id == 1)
        # Owner type 2 is an event in the global link-table enum.
        self.assertEqual(birth.citation_ids, (1,))
        john = next(p for p in self.tree.people if p.person_id == 1)
        # Owner type 7 is one of RootsMagic's person-level owner types.
        self.assertEqual(john.citation_ids, (1,))

    def test_media(self):
        # Three media rows, one of which has no file at all.
        self.assertEqual(len(self.tree.media), 3)
        media = self.tree.media[0]
        self.assertEqual(media.media_type, 1)
        self.assertEqual(media.media_path, "C:/photos/john.jpg")
        self.assertEqual(media.media_file, "john.jpg")
        john = next(p for p in self.tree.people if p.person_id == 1)
        # The reader reads every media link there is; the importer is
        # the one that leaves out the media item with no file.
        self.assertEqual(john.media_ids, (1, 3))

    def test_a_media_item_with_no_date(self):
        media = next(m for m in self.tree.media if m.media_id == 2)
        self.assertEqual(media.media_path, "C:/photos/house.jpg")
        self.assertTrue(media.date.is_empty)

    def test_an_event_with_no_date(self):
        event = next(e for e in self.tree.events if e.event_id == 7)
        self.assertTrue(event.date.is_empty)

    def test_repositories(self):
        self.assertEqual(len(self.tree.repositories), 1)
        repository = self.tree.repositories[0]
        self.assertEqual(repository.name, "Bristol Archives")
        self.assertEqual(repository.city, "Bristol")
        self.assertEqual(repository.url, "https://example.org/archives")
        source = self.tree.sources[0]
        self.assertEqual(source.repository_ids, (1,))

    def test_notes_are_collected_and_deduplicated(self):
        # John has a note, the birth event has a note, the family has a
        # note, the source has a note and a transcription, and the
        # citation has a note and a transcription.
        types = {note.note_type for note in self.tree.notes}
        self.assertIn("Person Note", types)
        self.assertIn("Event Note", types)
        self.assertIn("Family Note", types)
        self.assertIn("Source Note", types)
        self.assertIn("Source text", types)
        self.assertIn("Citation", types)

    def test_the_repository_note_is_a_repository_note(self):
        # A RootsMagic address becomes a Gramps repository, so the note
        # on it is a repository note and not a place note.
        note = next(n for n in self.tree.notes if n.note_type == "Repository Note")
        self.assertEqual(note.owners, ((OWNER_REPOSITORY, 1),))
        self.assertNotIn("Place Note", {n.note_type for n in self.tree.notes})

    def test_note_owners(self):
        john_note = next(
            note for note in self.tree.notes if note.note_type == "Person Note"
        )
        self.assertEqual(john_note.owners, ((OWNER_PERSON, 1),))
        self.assertIn("<b>", john_note.text)

    def test_orphans_are_counted(self):
        # Every citation in the fixture has an owner, so there should
        # be no orphan citations.
        self.assertNotIn("citations_without_owner", self.tree.dropped)


class TestPlaceDetailParent(unittest.TestCase):
    """A place detail whose parent no event names.

    The only reference to the master place is the *detail's* site, so
    the parent has to come across with the detail — otherwise the
    detail arrives with no parent, and the parent place itself is
    missing from the tree.
    """

    @classmethod
    def setUpClass(cls):
        cls._dir = tempfile.TemporaryDirectory(prefix="rm11_import_parent_")
        cls.path = build_rmtree(
            Path(cls._dir.name) / "fixture.rmtree", parent_only_via_site=True
        )
        cls.tree = read_tree(cls.path)

    @classmethod
    def tearDownClass(cls):
        cls._dir.cleanup()

    def test_the_parent_place_comes_across(self):
        place_ids = {p.place_id for p in self.tree.places}
        self.assertEqual(place_ids, {1, 3})

    def test_the_detail_knows_its_parent(self):
        detail = next(p for p in self.tree.places if p.place_id == 3)
        self.assertEqual(detail.parent_place_id, 1)

    def test_the_parent_is_a_place_that_is_imported(self):
        # A parent that is not imported is a parent the detail cannot
        # point at.
        places = {p.place_id for p in self.tree.places}
        detail = next(p for p in self.tree.places if p.place_id == 3)
        self.assertIn(detail.parent_place_id, places)

    def test_no_place_is_reported_as_dropped(self):
        # The parent came across, so no place was lost.
        self.assertNotIn("missing_places", self.tree.dropped)


class TestDanglingPlaceReference(unittest.TestCase):
    """An event that points at a place the database does not hold."""

    @classmethod
    def setUpClass(cls):
        cls._dir = tempfile.TemporaryDirectory(prefix="rm11_import_dangling_")
        cls.path = build_rmtree(
            Path(cls._dir.name) / "fixture.rmtree", dangling_place=True
        )
        cls.tree = read_tree(cls.path)

    @classmethod
    def tearDownClass(cls):
        cls._dir.cleanup()

    def test_the_reference_is_counted(self):
        # The reference goes nowhere, so it is said out loud rather than
        # lost.
        self.assertEqual(self.tree.dropped["missing_places"], 1)

    def test_the_places_that_are_there_still_come_across(self):
        place_ids = {p.place_id for p in self.tree.places}
        self.assertEqual(place_ids, {1})


class TestCitationsGrampsCannotHold(unittest.TestCase):
    """Citations attached where Gramps cannot follow them.

    RootsMagic attaches a citation to a source, and to another
    citation. Gramps can do neither, so those attachments are lost —
    and counted, rather than lost in silence.
    """

    @classmethod
    def setUpClass(cls):
        cls._dir = tempfile.TemporaryDirectory(prefix="rm11_import_citations_")
        cls.path = build_rmtree(
            Path(cls._dir.name) / "fixture.rmtree",
            citation_on_source=True,
            citation_on_citation=True,
        )
        cls.tree = read_tree(cls.path)

    @classmethod
    def tearDownClass(cls):
        cls._dir.cleanup()

    def test_a_citation_attached_to_a_source_is_counted(self):
        self.assertEqual(
            self.tree.dropped["citations_on_sources"],
            1,
        )

    def test_a_citation_attached_to_another_citation_is_counted(self):
        self.assertEqual(
            self.tree.dropped["citations_on_citations"],
            1,
        )

    def test_the_citations_still_come_across(self):
        # The attachment is lost; the citation is the researcher's work
        # and comes across.
        self.assertEqual(len(self.tree.citations), 3)

    def test_the_attachment_is_kept_on_the_record(self):
        # A citation attached to another citation is not a citation
        # nothing points at, so the attachment is kept on the record.
        citation = next(c for c in self.tree.citations if c.citation_id == 1)
        self.assertEqual(citation.citation_ids, (3,))

    def test_a_citation_nothing_points_at_is_still_counted(self):
        self.assertNotIn("citations_without_owner", self.tree.dropped)


class TestUnreadableCitationDetails(unittest.TestCase):
    """A detail blob the importer cannot read is counted, not lost."""

    @classmethod
    def setUpClass(cls):
        cls._dir = tempfile.TemporaryDirectory(prefix="rm11_import_test_")
        cls.path = build_rmtree(Path(cls._dir.name) / "fixture.rmtree")
        connection = sqlite3.connect(cls.path)
        connection.execute(
            "UPDATE CitationTable SET Fields = ? WHERE CitationID = 1",
            ("<Root><Fields><Field>",),
        )
        connection.commit()
        connection.close()
        cls.tree = read_tree(cls.path)

    @classmethod
    def tearDownClass(cls):
        cls._dir.cleanup()

    def test_the_citation_is_counted(self):
        self.assertEqual(self.tree.dropped["unreadable_citation_fields"], 1)

    def test_the_raw_text_is_carried_into_the_citation_note(self):
        content = next(
            note
            for note in self.tree.notes
            if (OWNER_CITATION, 1) in note.owners
            and "Detail fields, as RootsMagic wrote them:" in note.text
        )
        self.assertIn("<Root><Fields><Field>", content.text)

    def test_the_page_falls_back_to_the_citation_reference_number(self):
        # With no readable details there is no page to be had, so the
        # citation's own reference number stands in for it rather than
        # the citation arriving with nothing.
        self.assertEqual(self.tree.citations[0].page, "folio 12")


class TestUnreadableSourceDetails(unittest.TestCase):
    """A source detail blob the importer cannot read is counted, not lost."""

    @classmethod
    def setUpClass(cls):
        cls._dir = tempfile.TemporaryDirectory(prefix="rm11_import_test_")
        cls.path = build_rmtree(Path(cls._dir.name) / "fixture.rmtree")
        connection = sqlite3.connect(cls.path)
        connection.execute(
            "UPDATE SourceTable SET Fields = ? WHERE SourceID = 1",
            ("<Root><Fields><Field>",),
        )
        connection.commit()
        connection.close()
        cls.tree = read_tree(cls.path)

    @classmethod
    def tearDownClass(cls):
        cls._dir.cleanup()

    def test_the_source_is_counted(self):
        self.assertEqual(self.tree.dropped["unreadable_source_fields"], 1)

    def test_the_raw_text_is_carried_into_the_source_note(self):
        content = next(
            note
            for note in self.tree.notes
            if (OWNER_SOURCE, 1) in note.owners
            and "Detail fields, as RootsMagic wrote them:" in note.text
        )
        self.assertIn("<Root><Fields><Field>", content.text)

    def test_the_source_has_no_detail_fields_to_import(self):
        self.assertEqual(self.tree.sources[0].details, ())


class TestCitationRenderedFromTheSource(unittest.TestCase):
    """A citation whose every field is on the source.

    RootsMagic renders such a citation from the master's fields, and
    does not store the rendering on the citation row, so the importer
    has to work it out from the source template.
    """

    @classmethod
    def setUpClass(cls):
        cls._dir = tempfile.TemporaryDirectory(prefix="rm11_import_test_")
        cls.path = build_rmtree(
            Path(cls._dir.name) / "fixture.rmtree",
            citation_without_fields=True,
        )
        cls.tree = read_tree(cls.path)

    @classmethod
    def tearDownClass(cls):
        cls._dir.cleanup()

    def citation_notes(self, citation_id: int) -> list[str]:
        """The citation's own notes, in the order they were added."""
        return [
            note.text
            for note in self.tree.notes
            if (OWNER_CITATION, citation_id) in note.owners
            and note.note_type == "Citation"
        ]

    def test_the_citation_has_no_fields_of_its_own(self):
        citation = next(c for c in self.tree.citations if c.citation_id == 4)
        self.assertEqual(citation.details, ())

    def test_the_citation_text_is_rendered_from_the_source_fields(self):
        # Every field the citation is rendered from is on the source,
        # so the citation reads the way RootsMagic shows it.
        self.assertIn(
            "Footnote: Bristol Parish Office, <i>Bristol : City Press, 1851</i>",
            self.citation_notes(4),
        )

    def test_the_short_footnote_is_rendered_too(self):
        self.assertIn(
            "Short footnote: Bristol Parish Office, Bristol : City Press, 1851",
            self.citation_notes(4),
        )

    def test_the_citation_keeps_its_own_name(self):
        self.assertIn(
            "Citation name: Bristol 1851, p. 12",
            self.citation_notes(4),
        )


class TestRelationCodes(unittest.TestCase):
    """RootsMagic's parent-child relationship codes, read back."""

    @classmethod
    def setUpClass(cls):
        cls._dir = tempfile.TemporaryDirectory(prefix="rm11_import_test_")
        cls.path = build_relation_tree(Path(cls._dir.name) / "relations.rmtree")
        cls.tree = read_tree(cls.path)

    @classmethod
    def tearDownClass(cls):
        cls._dir.cleanup()

    def test_every_code_is_carried_through_unchanged(self):
        # The codes must survive the read as they are: 0 is Birth, and
        # a code read as a yes/no turns every ordinary biological child
        # into "no relationship".
        family = self.tree.families[0]
        self.assertEqual(len(family.children), len(RELATION_NAMES))
        for child in family.children:
            with self.subTest(child=child.child_id):
                self.assertIn(child.rel_father, RELATION_NAMES)
                self.assertIn(child.rel_mother, RELATION_NAMES)

    def test_the_codes_are_not_the_same_as_each_other(self):
        family = self.tree.families[0]
        fathers = {child.rel_father for child in family.children}
        mothers = {child.rel_mother for child in family.children}
        self.assertEqual(fathers, set(RELATION_NAMES))
        self.assertEqual(mothers, set(RELATION_NAMES))

    def test_a_relation_code_this_importer_does_not_know_is_counted(self):
        with tempfile.TemporaryDirectory() as directory:
            path = build_relation_tree(Path(directory) / "odd.rmtree", codes=[(42, 0)])
            tree = read_tree(path)
        self.assertEqual(
            tree.dropped["unknown_relation_codes"],
            1,
        )


class TestReadTreeErrors(unittest.TestCase):
    """Reading something that is not a RootsMagic database."""

    def test_missing_file(self):
        with self.assertRaises(FileNotFoundError):
            read_tree(Path(tempfile.gettempdir()) / "definitely-not-here.rmtree")

    def test_not_a_rootsmagic_database(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "not.rmtree"
            path.write_text("this is not a database")
            from rmread import SchemaError

            with self.assertRaises(SchemaError):
                read_tree(path)


if __name__ == "__main__":
    unittest.main()
