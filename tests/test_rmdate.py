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

"""The RootsMagic date vocabulary."""

from __future__ import annotations

import unittest

from rmimport.rmdate import (
    MOD_ABOUT,
    MOD_AFTER,
    MOD_BEFORE,
    MOD_FROM,
    MOD_NONE,
    MOD_RANGE,
    MOD_TEXT,
    QUAL_CALCULATED,
    QUAL_ESTIMATED,
    parse_date,
)


class TestParseDate(unittest.TestCase):
    """RootsMagic's date strings, parsed."""

    def test_exact_date(self):
        parsed = parse_date("12 JUN 1840")
        self.assertEqual(parsed.year, 1840)
        self.assertEqual(parsed.month, 6)
        self.assertEqual(parsed.day, 12)
        self.assertEqual(parsed.modifier, MOD_NONE)
        self.assertEqual(parsed.text, "12 JUN 1840")

    def test_month_and_year(self):
        parsed = parse_date("JUN 1840")
        self.assertEqual((parsed.year, parsed.month, parsed.day), (1840, 6, 0))

    def test_year_only(self):
        parsed = parse_date("1840")
        self.assertEqual((parsed.year, parsed.month, parsed.day), (1840, 0, 0))

    def test_about(self):
        parsed = parse_date("ABT 1840")
        self.assertEqual(parsed.modifier, MOD_ABOUT)
        self.assertEqual(parsed.year, 1840)

    def test_before(self):
        parsed = parse_date("BEF 1840")
        self.assertEqual(parsed.modifier, MOD_BEFORE)
        self.assertEqual(parsed.year, 1840)

    def test_after(self):
        parsed = parse_date("AFT 1840")
        self.assertEqual(parsed.modifier, MOD_AFTER)
        self.assertEqual(parsed.year, 1840)

    def test_estimated_quality(self):
        parsed = parse_date("EST 1840")
        self.assertEqual(parsed.quality, QUAL_ESTIMATED)
        self.assertEqual(parsed.year, 1840)

    def test_calculated_quality(self):
        parsed = parse_date("CAL 1840")
        self.assertEqual(parsed.quality, QUAL_CALCULATED)

    def test_between_is_a_range(self):
        parsed = parse_date("BET 1840 AND 1850")
        self.assertEqual(parsed.modifier, MOD_RANGE)
        self.assertEqual(parsed.year, 1840)
        self.assertEqual(parsed.stop_year, 1850)

    def test_from_to(self):
        parsed = parse_date("FROM 1840 TO 1850")
        self.assertEqual(parsed.modifier, MOD_FROM)
        self.assertEqual(parsed.year, 1840)
        self.assertEqual(parsed.stop_year, 1850)

    def test_range_of_full_dates(self):
        parsed = parse_date("BET 1 JAN 1840 AND 1 JAN 1850")
        self.assertEqual(parsed.modifier, MOD_RANGE)
        self.assertEqual((parsed.year, parsed.month, parsed.day), (1840, 1, 1))
        self.assertEqual((parsed.stop_year, parsed.stop_month, parsed.stop_day), (1850, 1, 1))

    def test_unparseable_text_is_kept(self):
        parsed = parse_date("about the feast of Saint Cuthbert")
        self.assertEqual(parsed.modifier, MOD_TEXT)
        self.assertEqual(parsed.text, "about the feast of Saint Cuthbert")
        self.assertEqual(parsed.year, 0)

    def test_unknown_is_empty(self):
        parsed = parse_date("UNKNOWN")
        self.assertEqual(parsed.year, 0)
        self.assertEqual(parsed.text, "UNKNOWN")

    def test_empty_string(self):
        parsed = parse_date("")
        self.assertEqual(parsed.year, 0)
        self.assertTrue(parsed.is_empty)

    def test_sort_date_is_the_fallback(self):
        # No text, but RootsMagic recorded a sortable date.
        parsed = parse_date("", 18400612)
        self.assertEqual((parsed.year, parsed.month, parsed.day), (1840, 6, 12))

    def test_sort_date_year_only(self):
        parsed = parse_date("", 18400000)
        self.assertEqual((parsed.year, parsed.month, parsed.day), (1840, 0, 0))

    def test_sort_date_is_used_when_the_text_does_not_parse(self):
        parsed = parse_date("sometime in the spring", 19000401)
        self.assertEqual((parsed.year, parsed.month, parsed.day), (1900, 4, 1))
        # The researcher's own words are still there.
        self.assertEqual(parsed.text, "sometime in the spring")

    def test_text_wins_over_sort_date(self):
        parsed = parse_date("12 JUN 1840", 19000401)
        self.assertEqual((parsed.year, parsed.month, parsed.day), (1840, 6, 12))

    def test_month_names_are_case_insensitive(self):
        parsed = parse_date("12 jun 1840")
        self.assertEqual(parsed.month, 6)

    def test_compound_flag(self):
        self.assertTrue(parse_date("BET 1840 AND 1850").is_compound)
        self.assertTrue(parse_date("FROM 1840 TO 1850").is_compound)
        self.assertFalse(parse_date("1840").is_compound)


if __name__ == "__main__":
    unittest.main()
