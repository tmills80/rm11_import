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
        self.assertEqual((parsed.stop_year, parsed.stop_month, parsed.stop_day), (1850, 1, 1))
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

    def test_a_quaker_date_is_kept_as_words(self):
        parsed = parse_date("Q12da 5mo 1588")
        self.assertEqual(parsed.modifier, MOD_TEXT)
        self.assertEqual(parsed.text, "Q12da 5mo 1588")

    def test_a_date_of_an_unknown_kind_is_still_a_date(self):
        # A kind this importer does not know: the numbers still come
        # across, and the prefix is kept so it can be counted.
        parsed = parse_date("R.+18670200.A+00000000..")
        self.assertEqual(parsed.year, 1867)
        self.assertEqual(parsed.month, 2)
        self.assertEqual(parsed.prefix, "R")
        self.assertEqual(parsed.modifier, MOD_ABOUT)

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

    def test_the_date_code_wins_over_the_sort_date(self):
        parsed = parse_date(
            "D.+18400612..+00000000..", (1900 + 10000) << 49 | (4 << 45) | (1 << 39) | 12
        )
        self.assertEqual((parsed.year, parsed.month, parsed.day), (1840, 6, 12))

    def test_compound_flag(self):
        self.assertTrue(parse_date("DR+18400000..+18500000..").is_compound)
        self.assertTrue(parse_date("DS+18400000..+18500000..").is_compound)
        self.assertFalse(parse_date("D.+18400000..+00000000..").is_compound)


if __name__ == "__main__":
    unittest.main()
