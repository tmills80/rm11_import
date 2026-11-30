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

"""RootsMagic dates → Gramps dates."""

from __future__ import annotations

from gramps.gen.errors import DateError
from gramps.gen.lib.date import Date

from .rmdate import (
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
    RmDate,
)

#: RootsMagic date modifier → Gramps ``Date.MOD_*``.
MODIFIER_MAP: dict[str, int] = {
    MOD_NONE: Date.MOD_NONE,
    MOD_BEFORE: Date.MOD_BEFORE,
    MOD_AFTER: Date.MOD_AFTER,
    MOD_ABOUT: Date.MOD_ABOUT,
    MOD_RANGE: Date.MOD_RANGE,
    MOD_SPAN: Date.MOD_SPAN,
    MOD_FROM: Date.MOD_FROM,
    MOD_TO: Date.MOD_TO,
    # Gramps has no "or": two conflicting dates. The first date is
    # kept as the value and both are in the text.
    MOD_OR: Date.MOD_NONE,
    MOD_TEXT: Date.MOD_TEXTONLY,
}

#: RootsMagic date quality → Gramps ``Date.QUAL_*``.
QUALITY_MAP: dict[str, int] = {
    QUAL_ESTIMATED: Date.QUAL_ESTIMATED,
    QUAL_CALCULATED: Date.QUAL_CALCULATED,
}


def to_gramps_date(rm_date: RmDate) -> Date:
    """Build a Gramps :class:`~gramps.gen.lib.date.Date` from an
    :class:`~rmimport.rmdate.RmDate`.

    RootsMagic stores a date as a code and renders the words from it.
    That rendering is kept in the date's text field, so a date Gramps
    could not make sense of is still readable in the Gramps UI rather
    than being lost.

    This never raises. RootsMagic records dates Gramps cannot hold —
    a date with no year at all, most of all — and one such date must
    not bring the import down.
    """
    date = Date()

    if rm_date.modifier == MOD_TEXT:
        # Nothing but words. Keep them verbatim.
        date.set_as_text(rm_date.text)
        return date

    modifier = MODIFIER_MAP.get(rm_date.modifier, Date.MOD_NONE)
    quality = QUALITY_MAP.get(rm_date.quality, Date.QUAL_NONE)

    has_date = bool(rm_date.year or rm_date.month or rm_date.day)

    if not has_date:
        # RootsMagic recorded no date at all. Gramps' way of saying
        # that is an empty Date, and its Date.set() will not build one:
        # the round-trip check behind set() cannot tell a date that is
        # unknown from a date that was never set, so it raises. The
        # modifier and the quality are set on their own instead, which
        # Gramps allows — it can hold a "before" with no date under it.
        if modifier in (Date.MOD_RANGE, Date.MOD_SPAN):
            # A range or a span in Gramps carries a second date, and
            # there is nothing here to put in either end, so the
            # modifier is left out. The words stay in the text.
            modifier = Date.MOD_NONE
        date.set_modifier(modifier)
        date.set_quality(quality)
        if rm_date.text:
            date.set_text_value(rm_date.text)
        return date

    if rm_date.is_compound:
        value = (
            rm_date.day,
            rm_date.month,
            rm_date.year,
            rm_date.double_year,
            rm_date.stop_day,
            rm_date.stop_month,
            rm_date.stop_year,
            rm_date.stop_double_year,
        )
    else:
        value = (rm_date.day, rm_date.month, rm_date.year, rm_date.double_year)

    try:
        date.set(quality, modifier, Date.CAL_GREGORIAN, value)
    except DateError:
        # Gramps refuses a day that does not exist in its month. A
        # Quaker date can name one, and so can a tree that was edited
        # by hand, so the day is dropped -- the words stay in the text
        # -- rather than letting one impossible date stop the import.
        date = Date()
        try:
            date.set(quality, modifier, Date.CAL_GREGORIAN, _without_days(value))
        except DateError:
            # Nothing else about this date will fit either. The words
            # are better than nothing.
            date = Date()
            date.set_as_text(rm_date.text)
            return date

    if rm_date.text:
        # The verbatim string. Gramps keeps it beside the parsed date
        # and shows it alongside; it does not change the sort value.
        date.set_text_value(rm_date.text)

    return date


def _without_days(value: tuple) -> tuple:
    """The same date value with the days taken out.

    A Gramps date value is ``(day, month, year, slash)`` for a simple
    date and ``(day, month, year, slash, day, month, year, slash)`` for
    a range, so the days are the first and the fifth.
    """
    parts = list(value)
    parts[0] = 0
    if len(parts) > 4:
        parts[4] = 0
    return tuple(parts)
