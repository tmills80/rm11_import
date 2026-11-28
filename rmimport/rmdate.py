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

"""RootsMagic's date vocabulary.

RootsMagic stores a date as two columns: a free-text ``Date`` string in
the researcher's own words (``"12 JUN 1840"``, ``"BEF 1840"``) and a
sortable ``SortDate`` integer (``18400612``). This module parses the
text column into a structured form.

The text is authoritative when it parses: it carries qualifiers
(``ABT``/``BEF``/``AFT``), ranges (``BET … AND …``, ``FROM … TO …``)
and month/day precision that ``SortDate`` has thrown away. The
``SortDate`` column is the fallback for the rows whose text is empty or
unparseable.

Deliberately free of any Gramps import: the result is a plain
dataclass, so this module can be tested without Gramps installed.
:mod:`rmimport.grampsdate` converts it into a
:class:`gramps.gen.lib.date.Date`.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

#: RootsMagic month abbreviations → month number.
MONTHS: dict[str, int] = {
    "JAN": 1,
    "FEB": 2,
    "MAR": 3,
    "APR": 4,
    "MAY": 5,
    "JUN": 6,
    "JUL": 7,
    "AUG": 8,
    "SEP": 9,
    "OCT": 10,
    "NOV": 11,
    "DEC": 12,
}

#: The modifier vocabulary this module produces. These strings are
#: mapped to Gramps' ``Date.MOD_*`` constants by
#: :mod:`rmimport.grampsdate` — they are kept independent of Gramps so
#: this module stays importable without it.
MOD_NONE = "none"
MOD_BEFORE = "before"
MOD_AFTER = "after"
MOD_ABOUT = "about"
MOD_RANGE = "range"
MOD_FROM = "from"
MOD_TEXT = "text"

#: The quality vocabulary this module produces.
QUAL_NONE = "none"
QUAL_ESTIMATED = "estimated"
QUAL_CALCULATED = "calculated"

#: Words RootsMagic writes in front of a date, and what they mean.
_QUALIFIER_WORDS: dict[str, tuple[str, str]] = {
    "ABT": (MOD_ABOUT, QUAL_NONE),
    "ABOUT": (MOD_ABOUT, QUAL_NONE),
    "BEF": (MOD_BEFORE, QUAL_NONE),
    "BEFORE": (MOD_BEFORE, QUAL_NONE),
    "AFT": (MOD_AFTER, QUAL_NONE),
    "AFTER": (MOD_AFTER, QUAL_NONE),
    "EST": (MOD_NONE, QUAL_ESTIMATED),
    "ESTIMATED": (MOD_NONE, QUAL_ESTIMATED),
    "CAL": (MOD_NONE, QUAL_CALCULATED),
    "CALCULATED": (MOD_NONE, QUAL_CALCULATED),
    "INT": (MOD_NONE, QUAL_ESTIMATED),
    "INTERPRETED": (MOD_NONE, QUAL_ESTIMATED),
}

_EXACT_RE = re.compile(
    r"^(?P<day>\d{1,2})\s+(?P<mon>[A-Za-z]{3,})\s+(?P<year>-?\d{1,4})$"
)
_MONTH_YEAR_RE = re.compile(r"^(?P<mon>[A-Za-z]{3,})\s+(?P<year>-?\d{1,4})$")
_YEAR_RE = re.compile(r"^(?P<year>-?\d{1,4})$")
_RANGE_RE = re.compile(
    r"^BET(?:WEEN)?\s+(?P<first>.+?)\s+AND\s+(?P<second>.+)$", re.IGNORECASE
)
_FROM_TO_RE = re.compile(
    r"^FROM\s+(?P<first>.+?)\s+TO\s+(?P<second>.+)$", re.IGNORECASE
)
_QUALIFIER_RE = re.compile(
    r"^(?P<word>[A-Za-z]+)\b\s*(?P<rest>.*)$"
)

#: Words RootsMagic writes that mean "the researcher has no date".
_UNKNOWN_WORDS = {"UNKNOWN", "UNK", "?", ""}


@dataclass(frozen=True)
class RmDate:
    """One parsed RootsMagic date.

    ``year`` / ``month`` / ``day`` are 0 when that component is not
    known. ``stop_year`` / ``stop_month`` / ``stop_day`` carry the
    second end of a range; they are 0 for a simple date.

    ``text`` is the original RootsMagic string, always kept — it is
    what the researcher typed, and it is the only faithful record of
    an unparseable date.
    """

    year: int = 0
    month: int = 0
    day: int = 0
    modifier: str = MOD_NONE
    quality: str = QUAL_NONE
    text: str = ""
    stop_year: int = 0
    stop_month: int = 0
    stop_day: int = 0

    @property
    def is_empty(self) -> bool:
        """True when nothing at all was recorded."""
        return (
            self.modifier == MOD_TEXT
            and not self.text
            or (
                self.modifier == MOD_NONE
                and not self.year
                and not self.month
                and not self.day
            )
        )

    @property
    def is_compound(self) -> bool:
        """True for a range, where a second date is present."""
        return self.modifier in (MOD_RANGE, MOD_FROM)


def _month_number(name: str) -> int:
    """Month number for a RootsMagic month abbreviation, or 0."""
    return MONTHS.get(name[:3].upper(), 0)


def _parse_simple(text: str) -> tuple[int, int, int]:
    """Parse ``"12 JUN 1840"`` / ``"JUN 1840"`` / ``"1840"``.

    Returns ``(year, month, day)`` with 0 for unknown components.
    """
    text = text.strip()

    match = _EXACT_RE.match(text)
    if match:
        month = _month_number(match.group("mon"))
        if not month:
            return (0, 0, 0)
        return (int(match.group("year")), month, int(match.group("day")))

    match = _MONTH_YEAR_RE.match(text)
    if match:
        month = _month_number(match.group("mon"))
        if not month:
            return (0, 0, 0)
        return (int(match.group("year")), month, 0)

    match = _YEAR_RE.match(text)
    if match:
        return (int(match.group("year")), 0, 0)

    return (0, 0, 0)


def _strip_qualifier(text: str) -> tuple[str, str, str]:
    """Split a leading qualifier word off a date string.

    Returns ``(rest, modifier, quality)``.
    """
    match = _QUALIFIER_RE.match(text.strip())
    if not match:
        return (text.strip(), MOD_NONE, QUAL_NONE)
    word = match.group("word").upper()
    if word not in _QUALIFIER_WORDS:
        return (text.strip(), MOD_NONE, QUAL_NONE)
    modifier, quality = _QUALIFIER_WORDS[word]
    return (match.group("rest").strip(), modifier, quality)


def parse_date(text: str, sort_date: int | None = None) -> RmDate:
    """Parse a RootsMagic date.

    Parameters
    ----------
    text
        The RootsMagic ``Date`` column. May be empty.
    sort_date
        The RootsMagic ``SortDate`` column — an ``YYYYMMDD`` integer.
        Used only when ``text`` yields nothing usable.

    Returns
    -------
    RmDate
        The parsed date. Never raises: an unparseable string comes
        back as ``MOD_TEXT`` with the original text preserved.
    """
    original = (text or "").strip()

    if not original or original.upper() in _UNKNOWN_WORDS:
        return _from_sort_date(sort_date, original)

    # Ranges first: their bodies contain spaces and words that the
    # simpler patterns would mis-read.
    match = _FROM_TO_RE.match(original)
    if match:
        first = _parse_simple(match.group("first"))
        second = _parse_simple(match.group("second"))
        if first[0] or second[0]:
            return RmDate(
                year=first[0],
                month=first[1],
                day=first[2],
                modifier=MOD_FROM,
                quality=QUAL_NONE,
                text=original,
                stop_year=second[0],
                stop_month=second[1],
                stop_day=second[2],
            )

    match = _RANGE_RE.match(original)
    if match:
        first = _parse_simple(match.group("first"))
        second = _parse_simple(match.group("second"))
        if first[0] or second[0]:
            return RmDate(
                year=first[0],
                month=first[1],
                day=first[2],
                modifier=MOD_RANGE,
                quality=QUAL_NONE,
                text=original,
                stop_year=second[0],
                stop_month=second[1],
                stop_day=second[2],
            )

    body, modifier, quality = _strip_qualifier(original)
    year, month, day = _parse_simple(body)
    if year or month or day:
        return RmDate(
            year=year,
            month=month,
            day=day,
            modifier=modifier,
            quality=quality,
            text=original,
        )

    # The text did not parse. If RootsMagic recorded a sortable date,
    # that is still real information — use it rather than dropping it.
    from_sort = _from_sort_date(sort_date, original)
    if from_sort.year or from_sort.month or from_sort.day:
        return from_sort

    # Nothing usable at all: keep the researcher's words.
    return RmDate(modifier=MOD_TEXT, text=original)


def _from_sort_date(sort_date: int | None, original: str) -> RmDate:
    """Build a date from the ``SortDate`` integer alone.

    RootsMagic's ``SortDate`` is ``YYYYMMDD``; a component it does not
    know is zero (``18400000`` for a year-only date, ``0`` for no date
    at all).
    """
    if not sort_date:
        return RmDate(modifier=MOD_TEXT, text=original)

    digits = str(int(sort_date))
    if len(digits) != 8:
        return RmDate(modifier=MOD_TEXT, text=original)

    year = int(digits[0:4])
    month = int(digits[4:6])
    day = int(digits[6:8])

    # RootsMagic writes 0000 for "month unknown" and 00 for "day
    # unknown" — but it also writes 0000 for the day, which is not a
    # valid day. Normalise anything out of range to "unknown".
    if not 1 <= month <= 12:
        month = 0
    if not 1 <= day <= 31:
        day = 0
    if month == 0:
        day = 0

    if not year and not month and not day:
        return RmDate(modifier=MOD_TEXT, text=original)

    return RmDate(year=year, month=month, day=day, text=original)
