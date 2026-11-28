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

from gramps.gen.lib.date import Date

from .rmdate import (
    MOD_ABOUT,
    MOD_AFTER,
    MOD_BEFORE,
    MOD_FROM,
    MOD_NONE,
    MOD_RANGE,
    MOD_TEXT,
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
    MOD_FROM: Date.MOD_FROM,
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

    The researcher's own words are kept in the date's text field, so
    a date Gramps could not make sense of is still readable in the
    Gramps UI rather than being lost.
    """
    date = Date()

    if rm_date.modifier == MOD_TEXT and not (
        rm_date.year or rm_date.month or rm_date.day
    ):
        # Nothing but words. Keep them verbatim.
        date.set_as_text(rm_date.text)
        return date

    modifier = MODIFIER_MAP.get(rm_date.modifier, Date.MOD_NONE)
    quality = QUALITY_MAP.get(rm_date.quality, Date.QUAL_NONE)

    if rm_date.is_compound:
        value = (
            rm_date.day,
            rm_date.month,
            rm_date.year,
            False,
            rm_date.stop_day,
            rm_date.stop_month,
            rm_date.stop_year,
            False,
        )
    else:
        value = (rm_date.day, rm_date.month, rm_date.year, False)

    date.set(quality, modifier, Date.CAL_GREGORIAN, value)

    if rm_date.text:
        # The verbatim string. Gramps keeps it beside the parsed date
        # and shows it alongside; it does not change the sort value.
        date.set_text_value(rm_date.text)

    return date
