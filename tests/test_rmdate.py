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

"""The RootsMagic date vocabulary.

RootsMagic stores a date as a fixed-layout code, not as the words a
researcher typed. The codes below are the ones that appear in real
RootsMagic 11 files.
"""

from __future__ import annotations

import unittest

from rmimport.rmdate import (
    MOD_ABOUT,
    MOD_AFTER,
    MOD_BEFORE,
    MOD_FROM,
    MOD_NONE,
    MOD_OR,
    MOD_RANGE,
    MOD_SPAN,
    MOD_TEXT,
    MOD_TO,
    QUAL_CALCULATED,
    QUAL_ESTIMATED,
    parse_date,
)


class TestParseDate(unittest.TestCase):
    """RootsMagic's date codes, parsed."""

    def test_exact_date(self):
        parsed = parse_date("D.+18400612..+00000000..")
        self.assertEqual(parsed.year, 1840)
        self.assertEqual(parsed.month, 6)
        self.assertEqual(parsed.day, 12)
        self.assertEqual(parsed.modifier, MOD_NONE)
        self.assertEqual(parsed.quality, "none")
        self.assertEqual(parsed.text, "12 Jun 1840")

    def test_month_and_year(self):
        parsed = parse_date("D.+18400600..+00000000..")
        self.assertEqual((parsed.year, parsed.month, parsed.day), (1840, 6, 0))
        self.assertEqual(parsed.text, "Jun 1840")

    def test_year_only(self):
        parsed = parse_date("D.+18400000..+00000000..")
        self.assertEqual((parsed.year, parsed.month, parsed.day), (1840, 0, 0))
        self.assertEqual(parsed.text, "1840")

    def test_before(self):
        parsed = parse_date("DB+18400000..+00000000..")
        self.assertEqual(parsed.modifier, MOD_BEFORE)
        self.assertEqual(parsed.year, 1840)
        self.assertEqual(parsed.text, "bef 1840")

    def test_after(self):
        parsed = parse_date("DA+18400000..+00000000..")
        self.assertEqual(parsed.modifier, MOD_AFTER)
        self.assertEqual(parsed.text, "aft 1840")

    def test_about_is_a_modifier(self):
        parsed = parse_date("D.+18400000.A+00000000..")
        self.assertEqual(parsed.modifier, MOD_ABOUT)
        self.assertEqual(parsed.year, 1840)
        self.assertEqual(parsed.text, "abt 1840")

    def test_estimated_is_a_quality(self):
        parsed = parse_date("D.+18400000.E+00000000..")
        self.assertEqual(parsed.quality, QUAL_ESTIMATED)
        self.assertEqual(parsed.modifier, MOD_NONE)
        self.assertEqual(parsed.text, "est 1840")

    def test_calculated_is_a_quality(self):
        parsed = parse_date("D.+18400000.L+00000000..")
        self.assertEqual(parsed.quality, QUAL_CALCULATED)

    def test_circa_is_about(self):
        parsed = parse_date("D.+18400000.C+00000000..")
        self.assertEqual(parsed.modifier, MOD_ABOUT)
        self.assertEqual(parsed.text, "ca 1840")

    def test_the_confidence_words_are_estimated(self):
        for code, word in (
            ("5", "prob"),
            ("4", "poss"),
            ("3", "lkly"),
            ("2", "appar"),
            ("1", "prhps"),
            ("?", "maybe"),
        ):
            parsed = parse_date(f"D.+18400000.{code}+00000000..")
            self.assertEqual(parsed.quality, QUAL_ESTIMATED, word)
            self.assertTrue(parsed.text.startswith(word + " "), word)

    def test_certain_is_an_exact_date(self):
        parsed = parse_date("D.+18400000.6+00000000..")
        self.assertEqual(parsed.quality, "none")
        self.assertEqual(parsed.text, "cert 1840")

    def test_between_and_is_a_range(self):
        parsed = parse_date("DR+18400000..+18500000..")
        self.assertEqual(parsed.modifier, MOD_RANGE)
        self.assertEqual(parsed.year, 1840)
        self.assertEqual(parsed.stop_year, 1850)
        self.assertEqual(parsed.text, "bet 1840 and 1850")

    def test_from_to_is_a_span(self):
        parsed = parse_date("DS+18400000..+18500000..")
        self.assertEqual(parsed.modifier, MOD_SPAN)
        self.assertEqual(parsed.year, 1840)
        self.assertEqual(parsed.stop_year, 1850)
        self.assertEqual(parsed.text, "from 1840 to 1850")

    def test_a_dash_is_a_period(self):
        parsed = parse_date("D-+18400101..+18500101..")
        self.assertEqual(parsed.modifier, MOD_SPAN)
        self.assertEqual((parsed.year, parsed.month, parsed.day), (1840, 1, 1))
        self.assertEqual(
            (parsed.stop_year, parsed.stop_month, parsed.stop_day), (1850, 1, 1)
        )
        self.assertEqual(parsed.text, "1 Jan 1840 – 1 Jan 1850")

    def test_from_and_to_on_their_own(self):
        self.assertEqual(parse_date("DF+18400000..+00000000..").modifier, MOD_FROM)
        self.assertEqual(parse_date("DT+18400000..+00000000..").modifier, MOD_TO)
        self.assertEqual(parse_date("DI+18400000..+00000000..").modifier, MOD_FROM)
        self.assertEqual(parse_date("DU+18400000..+00000000..").modifier, MOD_TO)
        self.assertEqual(parse_date("DY+18400000..+00000000..").modifier, MOD_BEFORE)

    def test_two_conflicting_dates(self):
        parsed = parse_date("DO+18400101..+18500101..")
        self.assertEqual(parsed.modifier, MOD_OR)
        self.assertEqual(parsed.year, 1840)
        self.assertEqual(parsed.stop_year, 1850)
        self.assertEqual(parsed.text, "1 Jan 1840 or 1 Jan 1850")

    def test_a_bc_year(self):
        parsed = parse_date("D.-01000101..+00000000..")
        self.assertEqual(parsed.year, -100)
        self.assertEqual(parsed.text, "1 Jan 100 BC")

    def test_a_double_year(self):
        parsed = parse_date("D.+16750215/.+00000000/.")
        self.assertEqual(parsed.year, 1675)
        self.assertEqual(parsed.text, "15 Feb 1675/6")

    def test_a_double_year_is_marked_as_one(self):
        # The year runs into the next one, so the importer has to know
        # that: Gramps holds it as a double date.
        parsed = parse_date("D.+16750215/.+00000000/.")
        self.assertTrue(parsed.double_year)
        self.assertFalse(parsed.stop_double_year)

    def test_a_double_year_in_a_range(self):
        parsed = parse_date("DR+16750215/.+16760215/.")
        self.assertTrue(parsed.double_year)
        self.assertTrue(parsed.stop_double_year)

    def test_a_year_that_is_not_doubled_is_not_marked_as_one(self):
        parsed = parse_date("D.+16750215..+00000000..")
        self.assertFalse(parsed.double_year)

    def test_a_double_year_in_a_decade(self):
        parsed = parse_date("D.+16790215/.+00000000/.")
        self.assertEqual(parsed.text, "15 Feb 1679/80")

    def test_a_double_year_in_a_century(self):
        parsed = parse_date("D.+16990215/.+00000000/.")
        self.assertEqual(parsed.text, "15 Feb 1699/1700")

    def test_a_literal_date_is_kept_as_words(self):
        parsed = parse_date("Tthe first Wednesday after the big fire in 1808")
        self.assertEqual(parsed.modifier, MOD_TEXT)
        self.assertEqual(parsed.text, "the first Wednesday after the big fire in 1808")
        self.assertEqual(parsed.year, 0)

    def test_a_quaker_date_the_researcher_typed_is_kept_as_words(self):
        # Not a code at all, so there is nothing to read in it.
        parsed = parse_date("Q12da 5mo 1588")
        self.assertEqual(parsed.modifier, MOD_TEXT)
        self.assertEqual(parsed.text, "Q12da 5mo 1588")

    def test_a_date_of_an_unknown_kind_is_still_a_date(self):
        # A kind this importer does not know: the numbers still come
        # across, and the prefix is kept so it can be counted.
        parsed = parse_date("X.+18670200.A+00000000..")
        self.assertEqual(parsed.year, 1867)
        self.assertEqual(parsed.month, 2)
        self.assertEqual(parsed.prefix, "X")
        self.assertEqual(parsed.modifier, MOD_ABOUT)

    def test_a_quaker_date_is_the_gregorian_date_it_falls_on(self):
        # "12da 11mo 1588" is 12 January 1589: the Quaker year began
        # in March, so its eleventh month is January of the next year.
        parsed = parse_date("Q.+15881112..+00000000..")
        self.assertEqual((parsed.year, parsed.month, parsed.day), (1589, 1, 12))
        self.assertEqual(parsed.prefix, "Q")
        self.assertEqual(parsed.text, "12da 11mo 1588")

    def test_a_quaker_month_in_the_same_year(self):
        # "12da 2mo 1588" is 12 April 1588.
        parsed = parse_date("Q.+15880212..+00000000..")
        self.assertEqual((parsed.year, parsed.month, parsed.day), (1588, 4, 12))

    def test_a_quaker_december(self):
        # "31da 10mo 1751" is 31 December 1751.
        parsed = parse_date("Q.+17511031..+00000000..")
        self.assertEqual((parsed.year, parsed.month, parsed.day), (1751, 12, 31))

    def test_a_quaker_date_after_1752_is_an_ordinary_date(self):
        # The Quaker calendar was abandoned in 1752, so from then on
        # RootsMagic stores an ordinary month under the "Q" type.
        parsed = parse_date("Q.+17520101..+00000000..")
        self.assertEqual((parsed.year, parsed.month, parsed.day), (1752, 1, 1))

    def test_a_double_dated_quaker_year(self):
        # A double year runs into the next one, and the year
        # RootsMagic sorts such a date by is the year after.
        parsed = parse_date("Q.+15880102/.+00000000..")
        self.assertEqual((parsed.year, parsed.month, parsed.day), (1589, 3, 2))
        self.assertEqual(parsed.text, "2da 1mo 1588/9")

    def test_a_double_dated_quaker_year_in_january(self):
        parsed = parse_date("Q.+15881102/.+00000000..")
        self.assertEqual((parsed.year, parsed.month, parsed.day), (1590, 1, 2))
        self.assertEqual(parsed.text, "2da 11mo 1588/9")

    def test_a_quaker_range(self):
        parsed = parse_date("QR+15881112..+15881201..")
        self.assertEqual((parsed.year, parsed.month, parsed.day), (1589, 1, 12))
        self.assertEqual(
            (parsed.stop_year, parsed.stop_month, parsed.stop_day), (1589, 2, 1)
        )
        self.assertEqual(parsed.modifier, MOD_RANGE)
        self.assertEqual(parsed.text, "bet 12da 11mo 1588 and 1da 12mo 1588")

    def test_a_quaker_date_that_names_a_day_that_does_not_exist(self):
        # "30da 12mo 1588" would be 30 February 1589, which is not a
        # date. The day is dropped; the words stay.
        parsed = parse_date("Q.+15881230..+00000000..")
        self.assertEqual((parsed.year, parsed.month, parsed.day), (1589, 2, 0))
        self.assertEqual(parsed.text, "30da 12mo 1588")

    def test_a_quarter_date_has_no_month(self):
        # The month field of a quarter date holds the quarter, so no
        # month is invented for it.
        parsed = parse_date("R.+20140100..+00000000..")
        self.assertEqual(parsed.year, 2014)
        self.assertEqual(parsed.month, 0)
        self.assertEqual(parsed.day, 0)
        self.assertEqual(parsed.quarter, 1)
        self.assertEqual(parsed.text, "Q1 2014")

    def test_the_fourth_quarter(self):
        parsed = parse_date("R.+20140400..+00000000..")
        self.assertEqual(parsed.quarter, 4)
        self.assertEqual(parsed.text, "Q4 2014")

    def test_a_quarter_range(self):
        parsed = parse_date("RR+20140100..+20150100..")
        self.assertEqual(parsed.modifier, MOD_RANGE)
        self.assertEqual(parsed.quarter, 1)
        self.assertEqual(parsed.text, "bet Q1 2014 and Q1 2015")

    def test_a_day_with_no_month_is_kept(self):
        # RootsMagic writes "13 ??? 1921" for a day whose month it does
        # not have, and Gramps holds that.
        parsed = parse_date("D.+19210013..+00000000..")
        self.assertEqual((parsed.year, parsed.month, parsed.day), (1921, 0, 13))
        self.assertEqual(parsed.text, "13 ??? 1921")

    def test_the_second_end_of_a_range_keeps_its_own_qualifier(self):
        # "about" belongs to the second date, so it is written with it.
        parsed = parse_date("DR+18590000..+19550000.A")
        self.assertEqual(parsed.text, "bet 1859 and abt 1955")
        self.assertEqual(parsed.stop_qualifier, "abt ")

    def test_the_second_ends_qualifier_is_not_the_whole_dates_quality(self):
        # Gramps holds one qualifier for a whole date, and the
        # researcher marked the second end only.
        parsed = parse_date("DR+18590000..+19550000.E")
        self.assertEqual(parsed.quality, "none")
        self.assertEqual(parsed.text, "bet 1859 and est 1955")

    def test_the_first_ends_qualifier_is_the_dates_own(self):
        parsed = parse_date("DR+18590000.A+19550000..")
        self.assertEqual(parsed.text, "bet abt 1859 and 1955")
        self.assertEqual(parsed.stop_qualifier, "")

    def test_no_date_at_all(self):
        parsed = parse_date(".")
        self.assertTrue(parsed.is_empty)
        self.assertEqual(parsed.text, "")

    def test_a_date_with_no_components_renders_no_words(self):
        # RootsMagic writes no words for a date with no year, no month
        # and no day — not "0".
        parsed = parse_date("DB+00000000..+00000000..")
        self.assertEqual(parsed.text, "bef")
        self.assertTrue(parsed.is_empty)

    def test_empty_string(self):
        parsed = parse_date("")
        self.assertEqual(parsed.year, 0)
        self.assertTrue(parsed.is_empty)

    def test_sort_date_is_the_fallback(self):
        # No date in the Date column, but RootsMagic recorded a
        # sortable one.
        parsed = parse_date("", (1840 + 10000) << 49 | (6 << 45) | (12 << 39) | 12)
        self.assertEqual((parsed.year, parsed.month, parsed.day), (1840, 6, 12))

    def test_sort_date_year_only(self):
        parsed = parse_date("", (1840 + 10000) << 49 | 12)
        self.assertEqual((parsed.year, parsed.month, parsed.day), (1840, 0, 0))

    def test_sort_date_with_no_year(self):
        # RootsMagic writes 6383 in the year of a date it knows the
        # month and the day of but not the year of.
        parsed = parse_date("", 16383 << 49 | (1 << 45) | (13 << 39) | 12)
        self.assertEqual((parsed.year, parsed.month, parsed.day), (0, 1, 13))

    def test_a_range_read_from_the_sort_date_has_no_end(self):
        # RootsMagic leaves the second date's bits empty when it
        # records no second date, and empty bits read back as ten
        # thousand years before the present. That would be the end of
        # the range.
        parsed = parse_date("", (1920 + 10000) << 49 | 15)
        self.assertEqual(parsed.modifier, MOD_RANGE)
        self.assertEqual(parsed.year, 1920)
        self.assertEqual(parsed.stop_year, 0)

    def test_a_span_read_from_the_sort_date_has_no_end(self):
        parsed = parse_date("", (1920 + 10000) << 49 | 18)
        self.assertEqual(parsed.modifier, MOD_SPAN)
        self.assertEqual(parsed.stop_year, 0)

    def test_a_range_read_from_the_sort_date_keeps_its_second_date(self):
        # The end of the range is still read when RootsMagic packed one.
        parsed = parse_date("", (1920 + 10000) << 49 | (1930 + 10000) << 20 | 15)
        self.assertEqual(parsed.stop_year, 1930)

    def test_a_bc_year_read_from_the_sort_date_is_still_a_bc_year(self):
        # RootsMagic packs a year before the present as 10000 minus
        # the year, so the empty bits are the only thing that means
        # "no year".
        parsed = parse_date("", (10000 - 1891) << 49 | 12)
        self.assertEqual(parsed.year, -1891)

    def test_an_unset_first_date_is_not_ten_thousand_years_ago(self):
        parsed = parse_date("", 15)
        self.assertEqual(parsed.year, 0)
        self.assertTrue(parsed.is_empty)

    def test_the_no_date_marker_does_not_become_a_date(self):
        # RootsMagic's "." is its "no date" marker, not a date.
        parsed = parse_date(".", 15)
        self.assertTrue(parsed.is_empty)
        self.assertEqual(parsed.text, "")

    def test_an_unknown_sort_date_modifier_is_said_so_in_the_text(self):
        # A modifier this importer does not know: the date is kept and
        # the modifier is dropped, so the date says so rather than
        # passing for an ordinary one.
        parsed = parse_date("", (1900 + 10000) << 49 | (5 << 45) | (1 << 39) | 33)
        self.assertEqual(parsed.year, 1900)
        self.assertEqual(parsed.modifier, MOD_NONE)
        self.assertTrue(parsed.unknown_modifier)
        self.assertEqual(parsed.text, "[unknown modifier] 1 May 1900")

    def test_an_unknown_date_code_modifier_is_said_so_in_the_text(self):
        # The same, for a date read from the date code rather than from
        # the SortDate.
        parsed = parse_date("DZ+19000501..+00000000..")
        self.assertEqual(parsed.year, 1900)
        self.assertEqual(parsed.modifier, MOD_NONE)
        self.assertTrue(parsed.unknown_modifier)
        self.assertEqual(parsed.text, "[unknown modifier] 1 May 1900")

    def test_an_unknown_modifier_in_a_quaker_date_is_said_so(self):
        parsed = parse_date("QZ+15881112..+00000000..")
        self.assertTrue(parsed.unknown_modifier)
        self.assertEqual(parsed.text, "[unknown modifier] 12da 11mo 1588")

    def test_an_unknown_modifier_in_a_quarter_date_is_said_so(self):
        parsed = parse_date("RZ+20140100..+00000000..")
        self.assertTrue(parsed.unknown_modifier)
        self.assertEqual(parsed.text, "[unknown modifier] Q1 2014")

    def test_a_known_date_code_modifier_is_not_an_unknown_one(self):
        parsed = parse_date("D.+19000501..+00000000..")
        self.assertFalse(parsed.unknown_modifier)
        self.assertEqual(parsed.text, "1 May 1900")

    def test_a_known_sort_date_modifier_is_not_an_unknown_one(self):
        parsed = parse_date("", (1900 + 10000) << 49 | (5 << 45) | (1 << 39) | 12)
        self.assertFalse(parsed.unknown_modifier)
        self.assertEqual(parsed.text, "1 May 1900")

    def test_a_known_modifier_with_no_word_is_not_an_unknown_one(self):
        # 21 is a span, and RootsMagic shows no word for it. It is
        # known all the same: a modifier with no word of its own is
        # not a modifier the importer cannot read.
        parsed = parse_date("", (1900 + 10000) << 49 | (5 << 45) | (1 << 39) | 21)
        self.assertEqual(parsed.modifier, MOD_SPAN)
        self.assertFalse(parsed.unknown_modifier)

    def test_the_date_code_wins_over_the_sort_date(self):
        parsed = parse_date(
            "D.+18400612..+00000000..",
            (1900 + 10000) << 49 | (4 << 45) | (1 << 39) | 12,
        )
        self.assertEqual((parsed.year, parsed.month, parsed.day), (1840, 6, 12))

    def test_compound_flag(self):
        self.assertTrue(parse_date("DR+18400000..+18500000..").is_compound)
        self.assertTrue(parse_date("DS+18400000..+18500000..").is_compound)
        self.assertFalse(parse_date("D.+18400000..+00000000..").is_compound)


if __name__ == "__main__":
    unittest.main()
