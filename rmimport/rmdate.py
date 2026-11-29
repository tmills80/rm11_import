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

RootsMagic does **not** store the researcher's words for a date. It
stores a fixed-layout code, and renders the words from it:

``D.+18910405..+00000000..``

is 5 April 1891. The layout is the same for every date, and the
positions mean:

===  ==================================================================
 1   ``D`` for a date, ``T`` for a literal the researcher typed that
     RM could not make sense of, ``Q`` for a Quaker date
 2   the *directional* modifier — before, after, from, to, between…
 3   ``-`` if the year is BC
 4-7 the year, ``0000`` for "no year"
 8-9 the month, ``00`` for "no month"
10-11 the day, ``00`` for "no day"
12   ``/`` when the year is a double year (1675/6)
13   the *qualitative* modifier — about, estimated, calculated, and the
     confidence words (certain, probably, possibly…)
14   ``-`` if the second year is BC
15-18 the second year
19-20 the second month
21-22 the second day
23   ``/`` when the second year is a double year
24   the qualitative modifier of the second date
===  ==================================================================

The evidence for this layout is Tom Holden's decoder for RootsMagic
dates and R. Steven Turley's bit-field description of ``SortDate``,
both published at https://sqlitetoolsforrootsmagic.com/, cross-checked
against RootsMagic's own help for the vocabulary the codes stand for.

The ``SortDate`` column is a packed 64-bit value that encodes the same
date for sorting. It is a fallback here, for the rows whose ``Date``
column is empty, and a cross-check on the rows that are not.

Deliberately free of any Gramps import: the result is a plain
dataclass, so this module can be tested without Gramps installed.
:mod:`rmimport.grampsdate` converts it into a
:class:`gramps.gen.lib.date.Date`.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

#: RootsMagic's month abbreviations, in the order it writes them.
MONTH_NAMES: tuple[str, ...] = (
    "",
    "Jan",
    "Feb",
    "Mar",
    "Apr",
    "May",
    "Jun",
    "Jul",
    "Aug",
    "Sep",
    "Oct",
    "Nov",
    "Dec",
)

#: The modifier vocabulary this module produces. These strings are
#: mapped to Gramps' ``Date.MOD_*`` constants by
#: :mod:`rmimport.grampsdate` — they are kept independent of Gramps so
#: this module stays importable without it.
MOD_NONE = "none"
MOD_BEFORE = "before"
MOD_AFTER = "after"
MOD_ABOUT = "about"
MOD_RANGE = "range"
MOD_SPAN = "span"
MOD_FROM = "from"
MOD_TO = "to"
MOD_OR = "or"
MOD_TEXT = "text"

#: The quality vocabulary this module produces.
QUAL_NONE = "none"
QUAL_ESTIMATED = "estimated"
QUAL_CALCULATED = "calculated"

#: The code for a date, laid out as RootsMagic writes it.
_CODE_RE = re.compile(
    r"(?P<kind>[A-Za-z])"
    r"(?P<modifier>[-.A-Za-z])"
    r"(?P<sign1>[+-])(?P<year1>\d{4})(?P<month1>\d{2})(?P<day1>\d{2})"
    r"(?P<sep1>[./])(?P<qual1>[A-Za-z0-9.?])"
    r"(?P<sign2>[+-])(?P<year2>\d{4})(?P<month2>\d{2})(?P<day2>\d{2})"
    r"(?P<sep2>[./])(?P<qual2>[A-Za-z0-9.?])$"
)

#: RootsMagic's directional modifier code → (modifier, the word it shows).
#:
#: "since" and "until" have no Gramps equivalent of their own; they are
#: the open-ended ends of a period, so they map to "from" and "to".
#: "by" means "no later than", so it maps to "before".
_DIRECTIONAL: dict[str, tuple[str, str]] = {
    ".": (MOD_NONE, ""),
    "A": (MOD_AFTER, "aft "),
    "B": (MOD_BEFORE, "bef "),
    "F": (MOD_FROM, "from "),
    "I": (MOD_FROM, "since "),
    "R": (MOD_RANGE, "bet "),
    "S": (MOD_SPAN, "from "),
    "T": (MOD_TO, "to "),
    "U": (MOD_TO, "until "),
    "Y": (MOD_BEFORE, "by "),
    "O": (MOD_OR, ""),
    "-": (MOD_SPAN, ""),
}

#: The word that joins the two dates of a range.
_RANGE_SEPARATORS: dict[str, str] = {
    "R": " and ",
    "S": " to ",
    "O": " or ",
    "-": " – ",
}

#: RootsMagic's qualitative modifier code → (modifier, quality, word).
#:
#: "about" and "circa" are modifiers in Gramps; "estimated" and
#: "calculated" are qualities. The confidence words have no Gramps
#: equivalent, so they become "estimated" — except "certain", which is
#: the same as no qualifier at all.
_QUALIFIERS: dict[str, tuple[str | None, str, str]] = {
    ".": (None, QUAL_NONE, ""),
    "A": (MOD_ABOUT, QUAL_NONE, "abt "),
    "C": (MOD_ABOUT, QUAL_NONE, "ca "),
    "E": (None, QUAL_ESTIMATED, "est "),
    "L": (None, QUAL_CALCULATED, "calc "),
    "S": (None, QUAL_ESTIMATED, "say "),
    "6": (None, QUAL_NONE, "cert "),
    "5": (None, QUAL_ESTIMATED, "prob "),
    "4": (None, QUAL_ESTIMATED, "poss "),
    "3": (None, QUAL_ESTIMATED, "lkly "),
    "2": (None, QUAL_ESTIMATED, "appar "),
    "1": (None, QUAL_ESTIMATED, "prhps "),
    "?": (None, QUAL_ESTIMATED, "maybe "),
}

#: The ``SortDate`` value RootsMagic stores for "no date at all".
NO_SORT_DATE = 9223372036854775807


@dataclass(frozen=True)
class RmDate:
    """One parsed RootsMagic date.

    ``year`` / ``month`` / ``day`` are 0 when that component is not
    known. ``stop_year`` / ``stop_month`` / ``stop_day`` carry the
    second end of a range; they are 0 for a simple date.

    ``text`` is the date as RootsMagic renders it — the words a
    researcher sees in RootsMagic — and is always kept. It is what
    Gramps shows beside the parsed date.

    ``prefix`` is the kind of code the date was stored as. It is "D"
    for an ordinary date; anything else is a kind this importer does
    not know, and the importer counts those rather than hiding them.

    ``double_year`` and ``stop_double_year`` mark a year that runs
    into the next one — RootsMagic writes 1675/6 — so that the two
    ends of a range can each be a double year.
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
    prefix: str = "D"
    double_year: bool = False
    stop_double_year: bool = False

    @property
    def is_empty(self) -> bool:
        """True when nothing at all was recorded."""
        return not (
            self.year
            or self.month
            or self.day
            or self.stop_year
            or self.stop_month
            or self.stop_day
            or (self.modifier == MOD_TEXT and self.text)
        )

    @property
    def is_compound(self) -> bool:
        """True for a range, where a second date is present."""
        return self.modifier in (MOD_RANGE, MOD_SPAN)


def _double_year_tail(year: int) -> str:
    """The second half of a double year, the way RootsMagic writes it.

    RootsMagic writes 1675/6, 1679/80 and 1699/1700: one digit for
    an ordinary year, two for a decade and four for a century.
    """
    following = year + 1
    if following % 100 == 0:
        return str(following)
    if following % 10 == 0:
        return f"{following % 100:02d}"
    return str(following % 10)


def _render(year: int, month: int, day: int, double_year: bool, bc: bool) -> str:
    """One date as RootsMagic writes it: "5 Apr 1891", "Apr 1891", "1891"."""
    if not (year or month or day):
        # Nothing to write. RootsMagic shows no words for a date with
        # no year, no month and no day, and neither should we.
        return ""
    parts: list[str] = []
    if day:
        parts.append(str(day))
    if month:
        parts.append(MONTH_NAMES[month])
    # A BC year is written as a plain number with "BC" after it; the
    # minus sign is the era, not part of the year.
    if year or not parts:
        parts.append(str(abs(year)))
    text = " ".join(parts)
    if double_year and year:
        text += "/" + _double_year_tail(abs(year))
    if bc:
        # RootsMagic puts BC after the date.
        text += " BC"
    return text


def _parts(sign: str, year: str, month: str, day: str) -> tuple[int, int, int]:
    """The numbers of one date, with 0 for the parts that are unknown."""
    number = int(year)
    if sign == "-":
        # A BC year: 100 BC is year 100 with the sign flipped.
        number = -number
    month_number = int(month)
    day_number = int(day)
    if not 1 <= month_number <= 12:
        month_number = 0
    if not 1 <= day_number <= 31:
        day_number = 0
    if month_number == 0:
        # A day without a month is not a day.
        day_number = 0
    return number, month_number, day_number


def parse_date(text: str, sort_date: int | None = None) -> RmDate:
    """Parse a RootsMagic date.

    Parameters
    ----------
    text
        The RootsMagic ``Date`` column — a code such as
        ``"D.+18910405..+00000000.."``, or the words of a date
        RootsMagic could not read, or ``"."`` for no date at all.
    sort_date
        The RootsMagic ``SortDate`` column — the packed 64-bit value.
        Used only when the ``Date`` column holds no date.

    Returns
    -------
    RmDate
        The parsed date. Never raises: a string this importer cannot
        read comes back as ``MOD_TEXT`` with the original text
        preserved.
    """
    original = (text or "").strip()

    if not original or original == ".":
        return _from_sort_date(sort_date, original)

    kind = original[0].upper()
    if kind == "T":
        # A literal date: RootsMagic could not make sense of what the
        # researcher typed, so it stored the words as they were.
        return RmDate(modifier=MOD_TEXT, text=original[1:].strip(), prefix="T")
    if kind == "Q":
        # A Quaker date: "12da 5mo 1588". RootsMagic keeps the words,
        # and Gramps has no place to put them, so they stay text.
        return RmDate(modifier=MOD_TEXT, text=original, prefix="Q")

    match = _CODE_RE.match(original)
    if not match:
        return RmDate(modifier=MOD_TEXT, text=original, prefix=kind)

    prefix = match.group("kind")
    code = match.group("modifier")
    modifier, modifier_word = _DIRECTIONAL.get(code, (MOD_NONE, ""))

    double_year_1 = match.group("sep1") == "/"
    double_year_2 = match.group("sep2") == "/"

    year_1, month_1, day_1 = _parts(
        match.group("sign1"),
        match.group("year1"),
        match.group("month1"),
        match.group("day1"),
    )
    year_2, month_2, day_2 = _parts(
        match.group("sign2"),
        match.group("year2"),
        match.group("month2"),
        match.group("day2"),
    )

    # A slash only means something when there is a year to double.
    double_year_1 = double_year_1 and bool(year_1)
    double_year_2 = double_year_2 and bool(year_2)

    # The qualitative modifier of the first date, and of the second if
    # the first has none.
    qualifier_1 = _QUALIFIERS.get(match.group("qual1"), (None, QUAL_NONE, ""))
    qualifier_2 = _QUALIFIERS.get(match.group("qual2"), (None, QUAL_NONE, ""))

    qualifier_modifier, quality, qualifier_word = qualifier_1
    if not qualifier_word:
        qualifier_modifier, quality, qualifier_word = qualifier_2

    # A Gramps date holds one modifier. The directional one wins,
    # because it is the one RootsMagic sorts by; the qualitative one
    # takes the modifier slot only when there is no directional one.
    if modifier == MOD_NONE and qualifier_modifier:
        modifier = qualifier_modifier

    text_out = modifier_word + qualifier_word
    text_out += _render(
        year_1, month_1, day_1, double_year_1, match.group("sign1") == "-"
    )
    if year_2 or month_2 or day_2:
        text_out += _RANGE_SEPARATORS.get(code, " ")
        text_out += _render(
            year_2, month_2, day_2, double_year_2, match.group("sign2") == "-"
        )

    return RmDate(
        year=year_1,
        month=month_1,
        day=day_1,
        modifier=modifier,
        quality=quality,
        text=text_out.strip(),
        stop_year=year_2,
        stop_month=month_2,
        stop_day=day_2,
        prefix=prefix,
        double_year=double_year_1,
        stop_double_year=double_year_2,
    )


def _from_sort_date(sort_date: int | None, original: str) -> RmDate:
    """Build a date from the ``SortDate`` value alone.

    ``SortDate`` is a packed 64-bit integer, not a number: the year
    starts at bit 49, the month at bit 45, the day at bit 39, the
    second date's day, month and year follow, and the modifier code is
    in the lowest ten bits.
    """
    if not sort_date or sort_date == NO_SORT_DATE:
        # No date at all. RootsMagic writes a single dot for that.
        return RmDate(text=original if original != "." else "")

    year = ((sort_date >> 49) & 0xFFFF) - 10000
    month = (sort_date >> 45) & 0xF
    day = (sort_date >> 39) & 0x3F
    stop_year = ((sort_date >> 20) & 0x3FFF) - 10000
    stop_month = (sort_date >> 16) & 0xF
    stop_day = (sort_date >> 10) & 0x3F
    flag = sort_date & 0x3FF

    # RootsMagic writes 15 in the month and 63 in the day of a date
    # that carries a modifier: the month and day are then unknown.
    if month == 15:
        month = 0
    if day == 63:
        day = 0
    if stop_month == 15:
        stop_month = 0
    if stop_day == 63:
        stop_day = 0
    if stop_year == 6383:
        stop_year = 0

    modifier, word = _SORT_DATE_MODIFIERS.get(flag, (MOD_NONE, ""))
    if modifier == MOD_NONE and flag != 12:
        # A modifier this importer does not know: keep the date, say
        # so in the text.
        modifier = MOD_NONE

    if not year and not month and not day:
        return RmDate(modifier=MOD_TEXT, text=original)

    text_out = word + _render(year, month, day, False, year < 0)
    return RmDate(
        year=year,
        month=month,
        day=day,
        modifier=modifier,
        quality=QUAL_NONE,
        text=text_out.strip(),
        stop_year=stop_year,
        stop_month=stop_month,
        stop_day=stop_day,
    )


#: ``SortDate``'s modifier code → (modifier, the word RootsMagic shows).
_SORT_DATE_MODIFIERS: dict[int, tuple[str, str]] = {
    0: (MOD_BEFORE, "bef "),
    3: (MOD_BEFORE, "by "),
    6: (MOD_TO, "to "),
    9: (MOD_TO, "until "),
    12: (MOD_NONE, ""),
    15: (MOD_RANGE, "bet "),
    18: (MOD_SPAN, "from "),
    21: (MOD_SPAN, ""),
    24: (MOD_OR, ""),
    27: (MOD_FROM, "from "),
    30: (MOD_FROM, "since "),
    31: (MOD_AFTER, "aft "),
}
