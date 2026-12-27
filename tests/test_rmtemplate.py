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

"""RootsMagic's source template language."""

from __future__ import annotations

import unittest

from rmimport.rmtemplate import field_types, render


class TestFields(unittest.TestCase):
    """The fields of a template, and the values they hold."""

    def test_a_field_is_replaced_by_its_value(self):
        self.assertEqual(
            render("[Author]", {"author": "Bristol Parish Office"}),
            "Bristol Parish Office",
        )

    def test_a_field_name_is_matched_without_regard_to_case(self):
        self.assertEqual(render("[AUTHOR]", {"author": "Bristol"}), "Bristol")

    def test_a_field_with_nothing_in_it_renders_as_nothing(self):
        self.assertEqual(render("[Author], [Title]", {"author": "Bristol"}), "Bristol,")

    def test_the_text_around_a_field_is_kept(self):
        self.assertEqual(
            render("[Author], <i>[Title]</i> ([Publisher]).", {"author": "A"}),
            "A, <i></i> ().",
        )

    def test_a_field_that_is_not_there_renders_as_nothing(self):
        self.assertEqual(render("[Author] [Title]", {"author": "A"}), "A")


class TestSwitches(unittest.TestCase):
    """The switches of a template."""

    def test_a_switch_writes_the_first_piece_with_a_value_in_it(self):
        self.assertEqual(
            render("<[Format],|digital image,>", {"format": "microfilm"}),
            "microfilm,",
        )

    def test_a_switch_writes_a_piece_with_no_field_in_it(self):
        self.assertEqual(
            render("<[Format],|digital image,>", {"format": ""}),
            "digital image,",
        )

    def test_a_value_switch_writes_its_true_branch(self):
        self.assertEqual(
            render("<?[Nurse]|He had a nurse.|He did not.>", {"nurse": "x"}),
            "He had a nurse.",
        )

    def test_a_value_switch_writes_its_false_branch(self):
        self.assertEqual(
            render("<?[Nurse]|He had a nurse.|He did not.>", {"nurse": ""}),
            "He did not.",
        )

    def test_a_private_switch_writes_the_private_text(self):
        self.assertEqual(
            render("<![Address]|(The address is private.)>", {"address": "12 High St"}),
            "12 High St",
        )

    def test_a_switch_about_people_renders_as_nothing(self):
        # The gender, living and plural switches ask about people, and
        # a source template has no people to ask about.
        self.assertEqual(render("<@He is living.|He is not.>", {}), "")


class TestFormattingCodes(unittest.TestCase):
    """The formatting codes of a template."""

    def test_italic_and_bold_are_kept_for_the_note_pipeline(self):
        self.assertEqual(
            render("<i>[Title]</i>", {"title": "Register"}),
            "<i>Register</i>",
        )

    def test_a_code_the_pipeline_cannot_read_is_dropped(self):
        # The text stays; the tag would sit in the note as a defect.
        self.assertEqual(render("<sc>[Title]</sc>", {"title": "Register"}), "Register")

    def test_a_escaped_character_is_printed_as_itself(self):
        self.assertEqual(render("/[not a field/]", {}), "[not a field]")


class TestOptions(unittest.TestCase):
    """The options on a field."""

    def test_caps(self):
        self.assertEqual(render("[Author:Caps]", {"author": "bristol"}), "Bristol")

    def test_upper(self):
        self.assertEqual(render("[Author:Upper]", {"author": "Bristol"}), "BRISTOL")

    def test_lower(self):
        self.assertEqual(render("[Author:Lower]", {"author": "Bristol"}), "bristol")

    def test_proper(self):
        self.assertEqual(
            render("[Author:Proper]", {"author": "bristol parish office"}),
            "Bristol Parish Office",
        )

    def test_the_abbreviation_before_the_bar_is_written(self):
        self.assertEqual(
            render("[Address]", {"address": "Post Office Box 1010 || PO Box 1010"}),
            "Post Office Box 1010",
        )

    def test_the_abbreviation_after_the_bar_is_written_when_asked_for(self):
        self.assertEqual(
            render(
                "[Address:Abbrev]", {"address": "Post Office Box 1010 || PO Box 1010"}
            ),
            "PO Box 1010",
        )


class TestNameOptions(unittest.TestCase):
    """The options that need to know a field holds a name."""

    def test_reverse_puts_the_surname_first(self):
        self.assertEqual(
            render("[Author:Reverse]", {"author": "Major Thomas Grong"}),
            "Grong, Major Thomas",
        )

    def test_surname(self):
        self.assertEqual(
            render("[Author:Surname]", {"author": "Thomas Grong"}), "Grong"
        )

    def test_given(self):
        self.assertEqual(render("[Author:Given]", {"author": "Thomas Grong"}), "Thomas")

    def test_a_name_written_surname_first_keeps_its_order(self):
        self.assertEqual(
            render("[Author:Reverse]", {"author": "Grong, Thomas"}),
            "Grong, Thomas",
        )


class TestPlaceOptions(unittest.TestCase):
    """The options that need to know a field holds a place."""

    def test_reverse_puts_the_parts_the_other_way_round(self):
        self.assertEqual(
            render(
                "[Place:Reverse]",
                {"place": "Ames, Story, Iowa, United States"},
                {"place": "place"},
            ),
            "United States. Iowa. Story. Ames",
        )

    def test_first_and_last(self):
        fields = {"place": "Ames, Story, Iowa, United States"}
        types = {"place": "place"}
        self.assertEqual(render("[Place:First]", fields, types), "Ames")
        self.assertEqual(render("[Place:Last]", fields, types), "United States")


class TestDateOptions(unittest.TestCase):
    """The options that need to know a field holds a date."""

    def test_the_year_of_a_date(self):
        self.assertEqual(
            render("[PubDate:Year]", {"pubdate": "12 Feb 1851"}, {"pubdate": "date"}),
            "1851",
        )

    def test_the_year_of_a_date_in_rootsmagics_own_code(self):
        self.assertEqual(
            render(
                "[PubDate:Year]",
                {"pubdate": "D.+18510212..+00000000.."},
                {"pubdate": "date"},
            ),
            "1851",
        )


class TestFieldTypes(unittest.TestCase):
    """The kinds of field a template defines."""

    def test_the_kinds_are_read_out_of_the_definitions(self):
        blob = (
            '<?xml version="1.0" encoding="UTF-8"?>'
            "<Root><Fields>"
            "<Field><Name>Author</Name><Type>Name</Type></Field>"
            "<Field><Name>PubDate</Name><Type>Date</Type></Field>"
            "</Fields></Root>"
        )
        self.assertEqual(
            field_types(blob),
            {"author": "name", "pubdate": "date"},
        )

    def test_definitions_that_cannot_be_read_leave_the_kinds_unknown(self):
        self.assertEqual(field_types(b"not xml at all"), {})

    def test_there_are_no_definitions_at_all(self):
        self.assertEqual(field_types(None), {})


class TestOneLine(unittest.TestCase):
    """A rendered citation is one line."""

    def test_a_line_break_in_a_value_does_not_break_the_note(self):
        self.assertEqual(render("[Author]", {"author": "one\ntwo"}), "one two")


if __name__ == "__main__":
    unittest.main()
